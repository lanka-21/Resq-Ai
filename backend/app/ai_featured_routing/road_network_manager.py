"""
OSMnx road-network downloader and local cache manager for AI-Featured Routing.

Builds a local drivable OpenStreetMap road graph strictly from the saved
geographical areas (AREA-1 .. AREA-4) plus a configurable surrounding buffer
(default 1.5 km, ~1-2 km). Does NOT download Shivamogga district or Karnataka-wide data.
Does NOT import or reuse the main ResQAI GIS module.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import networkx as nx
import osmnx as ox
from pyproj import Transformer
from shapely.geometry import Point, mapping, shape
from shapely.ops import transform, unary_union

from backend.app.ai_featured_routing.repository import get_all_areas


CACHE_DIR = Path(__file__).resolve().parent / "cache"

_TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
_FROM_UTM = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)

# Emergency vehicle speed profile (km/h) for Indian urban/semi-urban road classes
DEFAULT_HWY_SPEEDS_KPH: dict[str, float] = {
    "motorway": 70.0,
    "motorway_link": 45.0,
    "trunk": 55.0,
    "trunk_link": 40.0,
    "primary": 45.0,
    "primary_link": 35.0,
    "secondary": 38.0,
    "secondary_link": 30.0,
    "tertiary": 32.0,
    "tertiary_link": 25.0,
    "residential": 25.0,
    "unclassified": 25.0,
    "service": 20.0,
    "living_street": 15.0,
}
DEFAULT_FALLBACK_SPEED_KPH = 30.0

_CACHE_LOCK = threading.Lock()
_MEMORY_CACHE: dict[str, "RoadNetworkBundle"] = {}


@dataclass
class RoadNetworkBundle:
    """Loaded local OSMnx road graph + its metric/WGS84 coverage geometry."""
    graph: nx.MultiDiGraph
    coverage_wgs84: Any
    coverage_utm: Any
    coverage_geojson: dict[str, Any]
    areas_included: list[str]
    buffer_meters: float
    cache_key: str
    cache_file: str
    cache_hit: bool
    node_count: int
    edge_count: int
    total_road_length_km: float


def _parse_valid_polygon(geojson: dict[str, Any]):
    """Parse GeoJSON Polygon/MultiPolygon into a valid Shapely geometry."""
    geom = shape(geojson)
    if geom.is_empty:
        return None
    if not geom.is_valid:
        geom = geom.buffer(0)
    if geom.is_empty:
        return None
    return geom


def project_wgs_to_utm(geom):
    """Project a Shapely geometry from WGS84 (EPSG:4326) to UTM 43N (EPSG:32643)."""
    return transform(_TO_UTM.transform, geom)


def project_utm_to_wgs(geom):
    """Project a Shapely geometry from UTM 43N (EPSG:32643) to WGS84 (EPSG:4326)."""
    return transform(_FROM_UTM.transform, geom)


def point_to_utm(lat: float, lon: float) -> Point:
    """Convert a WGS84 (lat, lon) coordinate to a UTM 43N Shapely Point."""
    x, y = _TO_UTM.transform(lon, lat)
    return Point(x, y)


def is_point_in_coverage(lat: float, lon: float, coverage_utm) -> tuple[bool, float]:
    """
    Check whether (lat, lon) lies inside the buffered local routing coverage.
    Returns (is_inside, distance_to_coverage_boundary_km).
    """
    pt_utm = point_to_utm(lat, lon)
    if coverage_utm.covers(pt_utm):
        return True, 0.0
    dist_km = float(coverage_utm.distance(pt_utm)) / 1000.0
    return False, round(dist_km, 3)


def _compute_cache_key(areas: list[dict], buffer_meters: float) -> str:
    """Compute a deterministic hash from saved area polygons and buffer radius."""
    canonical_items = []
    for area in sorted(areas, key=lambda a: (a.get("id", 0), a.get("area_name", ""))):
        canonical_items.append({
            "id": area.get("id"),
            "area_name": area.get("area_name"),
            "polygon_geojson": area.get("polygon_geojson"),
        })
    payload = {
        "areas": canonical_items,
        "buffer_meters": round(float(buffer_meters), 1),
        "network_type": "drive",
        "version": "v1",
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _normalize_graph_edge_attributes(graph: nx.MultiDiGraph) -> float:
    """
    Ensure every edge has numeric length (m), speed_kph, and travel_time (s).
    Returns total one-way/directed edge length in km for diagnostics.
    """
    total_length_m = 0.0
    for u, v, k, data in graph.edges(keys=True, data=True):
        length_m = data.get("length")
        try:
            length_m = float(length_m) if length_m is not None else 0.0
        except (TypeError, ValueError):
            length_m = 0.0

        if length_m <= 0.0:
            # Fallback to metric distance between endpoint nodes if length missing
            u_node = graph.nodes[u]
            v_node = graph.nodes[v]
            p_u = point_to_utm(float(u_node["y"]), float(u_node["x"]))
            p_v = point_to_utm(float(v_node["y"]), float(v_node["x"]))
            length_m = max(1.0, float(p_u.distance(p_v)))

        speed_kph = data.get("speed_kph")
        try:
            speed_kph = float(speed_kph) if speed_kph is not None else DEFAULT_FALLBACK_SPEED_KPH
        except (TypeError, ValueError):
            speed_kph = DEFAULT_FALLBACK_SPEED_KPH
        if speed_kph <= 0.0:
            speed_kph = DEFAULT_FALLBACK_SPEED_KPH

        travel_time_s = data.get("travel_time")
        try:
            travel_time_s = float(travel_time_s) if travel_time_s is not None else 0.0
        except (TypeError, ValueError):
            travel_time_s = 0.0
        if travel_time_s <= 0.0:
            travel_time_s = length_m / (speed_kph * (1000.0 / 3600.0))

        data["length"] = length_m
        data["speed_kph"] = speed_kph
        data["travel_time"] = travel_time_s
        total_length_m += length_m

    return round(total_length_m / 1000.0, 3)


def _build_coverage_from_areas(areas: list[dict], buffer_meters: float):
    """Build union + metric-buffered coverage polygon from saved areas."""
    area_geoms_wgs = []
    area_names = []
    for area in areas:
        geom = _parse_valid_polygon(area.get("polygon_geojson", {}))
        if geom is not None:
            area_geoms_wgs.append(geom)
            area_names.append(area.get("area_name", f"Area-{area.get('id')}"))

    if not area_geoms_wgs:
        raise ValueError(
            "Saved geographical areas contain no valid polygons. "
            "Cannot construct local OSMnx road network."
        )

    union_wgs = unary_union(area_geoms_wgs)
    union_utm = project_wgs_to_utm(union_wgs)
    coverage_utm = union_utm.buffer(float(buffer_meters), join_style=1)
    coverage_wgs84 = project_utm_to_wgs(coverage_utm)

    if not coverage_wgs84.is_valid:
        coverage_wgs84 = coverage_wgs84.buffer(0)

    return coverage_wgs84, coverage_utm, area_names


def get_or_build_local_road_network(
    buffer_meters: float = 1500.0,
    force_refresh: bool = False,
    areas: list[dict] | None = None,
) -> RoadNetworkBundle:
    """
    Load the cached local OSMnx drivable road network for the saved areas,
    or download and cache it locally if not yet present.
    """
    if areas is None:
        areas = get_all_areas()

    if not areas:
        raise ValueError(
            "No saved geographical areas found in ai_routing_areas. "
            "Create AREA-1..AREA-4 before running GIS routing."
        )

    cache_key = _compute_cache_key(areas, buffer_meters)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    graphml_path = CACHE_DIR / f"road_network_{cache_key}.graphml"

    with _CACHE_LOCK:
        if not force_refresh and cache_key in _MEMORY_CACHE:
            cached = _MEMORY_CACHE[cache_key]
            return RoadNetworkBundle(
                graph=cached.graph,
                coverage_wgs84=cached.coverage_wgs84,
                coverage_utm=cached.coverage_utm,
                coverage_geojson=cached.coverage_geojson,
                areas_included=list(cached.areas_included),
                buffer_meters=cached.buffer_meters,
                cache_key=cached.cache_key,
                cache_file=cached.cache_file,
                cache_hit=True,
                node_count=cached.node_count,
                edge_count=cached.edge_count,
                total_road_length_km=cached.total_road_length_km,
            )

        coverage_wgs84, coverage_utm, area_names = _build_coverage_from_areas(
            areas, buffer_meters
        )
        coverage_geojson = mapping(coverage_wgs84)

        cache_hit = False
        if not force_refresh and graphml_path.exists():
            graph = ox.load_graphml(
                graphml_path,
                edge_dtypes={
                    "length": float,
                    "speed_kph": float,
                    "travel_time": float,
                },
            )
            cache_hit = True
        else:
            # Download local drivable street network strictly within the buffered saved areas
            graph = ox.graph_from_polygon(
                coverage_wgs84,
                network_type="drive",
                simplify=True,
                retain_all=True,
                truncate_by_edge=True,
            )
            if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
                raise RuntimeError(
                    "OSMnx returned an empty road network for the configured area coverage."
                )

            graph = ox.routing.add_edge_speeds(
                graph,
                hwy_speeds=DEFAULT_HWY_SPEEDS_KPH,
                fallback=DEFAULT_FALLBACK_SPEED_KPH,
            )
            graph = ox.routing.add_edge_travel_times(graph)
            _normalize_graph_edge_attributes(graph)
            ox.save_graphml(graph, filepath=graphml_path)

        total_length_km = _normalize_graph_edge_attributes(graph)

        bundle = RoadNetworkBundle(
            graph=graph,
            coverage_wgs84=coverage_wgs84,
            coverage_utm=coverage_utm,
            coverage_geojson=coverage_geojson,
            areas_included=area_names,
            buffer_meters=float(buffer_meters),
            cache_key=cache_key,
            cache_file=str(graphml_path.name),
            cache_hit=cache_hit,
            node_count=graph.number_of_nodes(),
            edge_count=graph.number_of_edges(),
            total_road_length_km=total_length_km,
        )
        _MEMORY_CACHE[cache_key] = bundle
        return bundle
