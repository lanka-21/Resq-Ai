"""
Road-network GIS routing engine for AI-Featured Routing.

Operates strictly on the local OSMnx MultiDiGraph built for the saved areas:
  - Spatial indexing via Shapely STRtree in UTM Zone 43N (EPSG:32643)
  - Blocked-road polygon filtering (never mutates cached base graph or DB)
  - Defensible affected-area road-access origin selection
  - Validated nearest-road-node snapping for origins and destinations
  - Admissible A* shortest-travel-time routing (with optional alternative branch)
  - True street-following GeoJSON LineString geometry reconstruction
  - Honest unreachability reporting (no straight-line fallback)
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import networkx as nx
from shapely.geometry import LineString, Point
from shapely.prepared import prep
from shapely.strtree import STRtree

from backend.app.ai_featured_routing.gis_schemas import (
    BlockedRoadOverlay,
    SnappedPointInfo,
)
from backend.app.ai_featured_routing.road_network_manager import (
    point_to_utm,
    project_wgs_to_utm,
)


MAX_ORIGIN_SNAP_DISTANCE_M = 1000.0
MAX_DEST_SNAP_DISTANCE_M = 1000.0
# Upper-bound emergency travel speed for admissible A* heuristic (80 km/h -> 22.222 m/s)
_MAX_HEURISTIC_SPEED_MPS = 80.0 * (1000.0 / 3600.0)


@dataclass
class BlockedRoadsResult:
    """Result of applying active blocked-road / exclusion polygons to the graph."""
    working_graph: nx.MultiDiGraph
    overlays: list[BlockedRoadOverlay]
    blocked_edges_removed: int
    active_zones: list[tuple[dict, Any, Any]]  # (row, geom_wgs, prepared_geom_wgs)


@dataclass
class ComputedRoute:
    """Internal result of routing from an origin node to a destination node."""
    reachable: bool
    reason: str
    road_distance_km: float | None = None
    estimated_travel_time_min: float | None = None
    route_geojson: dict[str, Any] | None = None
    road_names: list[str] | None = None
    highway_types: list[str] | None = None
    edge_count: int = 0
    node_path_length: int = 0
    node_path: list[int] | None = None
    edge_keys: list[tuple[int, int, int]] | None = None


class RoadGraphIndex:
    """
    Fast metric spatial index over active road nodes in UTM Zone 43N (EPSG:32643).
    Filters to nodes with degree > 0 so snapping never lands on isolated 0-edge vertices.
    """

    def __init__(self, graph: nx.MultiDiGraph):
        self.graph = graph
        self.node_ids: list[int] = []
        self.node_pts_utm: list[Point] = []
        self.node_coords_utm: dict[int, tuple[float, float]] = {}
        self.node_coords_wgs: dict[int, tuple[float, float]] = {}

        for nid, data in graph.nodes(data=True):
            lat = float(data["y"])
            lon = float(data["x"])
            pt_utm = point_to_utm(lat, lon)
            self.node_coords_utm[nid] = (pt_utm.x, pt_utm.y)
            self.node_coords_wgs[nid] = (lat, lon)

            if graph.degree(nid) > 0:
                self.node_ids.append(nid)
                self.node_pts_utm.append(pt_utm)

        self._tree = STRtree(self.node_pts_utm) if self.node_pts_utm else None

    def nearest_node(self, lat: float, lon: float) -> tuple[int | None, float | None]:
        """Return (node_id, snap_distance_meters) for the closest active road node."""
        if self._tree is None or not self.node_ids:
            return None, None
        target_pt = point_to_utm(lat, lon)
        idx = int(self._tree.nearest(target_pt))
        nid = self.node_ids[idx]
        dist_m = float(target_pt.distance(self.node_pts_utm[idx]))
        return nid, round(dist_m, 2)

    def nodes_within_polygon(self, polygon_utm) -> list[tuple[int, Point]]:
        """Return all active road nodes falling inside the given UTM polygon."""
        if self._tree is None or polygon_utm is None or polygon_utm.is_empty:
            return []
        prepared = prep(polygon_utm)
        candidate_indices = self._tree.query(polygon_utm)
        results: list[tuple[int, Point]] = []
        for idx in candidate_indices:
            pt = self.node_pts_utm[int(idx)]
            if prepared.covers(pt):
                results.append((self.node_ids[int(idx)], pt))
        return results

    def utm_distance_m(self, u: int, v: int) -> float:
        """Metric Euclidean distance between two graph nodes in UTM 43N."""
        ux, uy = self.node_coords_utm[u]
        vx, vy = self.node_coords_utm[v]
        return math.hypot(vx - ux, vy - uy)


def apply_blocked_roads(
    base_graph: nx.MultiDiGraph,
    blocked_roads: list[dict],
    disaster_id: int,
) -> BlockedRoadsResult:
    """
    Create a working copy of base_graph and remove any road segments
    intersecting active blocked-road polygons (global or matching disaster_id).
    Never mutates base_graph or database records.
    """
    working_graph = base_graph.copy()

    applicable: list[tuple[dict, Any, Any]] = []
    for row in blocked_roads:
        b_disaster_id = row.get("disaster_id")
        if b_disaster_id is not None and b_disaster_id != disaster_id:
            continue
        geojson = row.get("polygon_geojson")
        if not isinstance(geojson, dict):
            continue
        try:
            from shapely.geometry import shape
            geom = shape(geojson)
            if geom.is_empty:
                continue
            if not geom.is_valid:
                geom = geom.buffer(0)
                if geom.is_empty:
                    continue
            applicable.append((row, geom, prep(geom)))
        except Exception:
            continue

    if not applicable:
        return BlockedRoadsResult(
            working_graph=working_graph,
            overlays=[],
            blocked_edges_removed=0,
            active_zones=[],
        )

    edges_to_remove: set[tuple[Any, Any, Any]] = set()
    counts_by_id: dict[int, int] = {row["id"]: 0 for row, _, _ in applicable}

    for u, v, k, data in working_graph.edges(keys=True, data=True):
        geom = data.get("geometry")
        if geom is None:
            u_node = working_graph.nodes[u]
            v_node = working_graph.nodes[v]
            geom = LineString([
                (float(u_node["x"]), float(u_node["y"])),
                (float(v_node["x"]), float(v_node["y"])),
            ])
        for row, _, prepared_poly in applicable:
            if prepared_poly.intersects(geom):
                edges_to_remove.add((u, v, k))
                counts_by_id[row["id"]] += 1

    for u, v, k in edges_to_remove:
        if working_graph.has_edge(u, v, k):
            working_graph.remove_edge(u, v, k)

    overlays = [
        BlockedRoadOverlay(
            id=row["id"],
            disaster_id=row.get("disaster_id"),
            reason=row.get("reason"),
            polygon_geojson=row["polygon_geojson"],
            edges_blocked_count=counts_by_id.get(row["id"], 0),
        )
        for row, _, _ in applicable
    ]
    return BlockedRoadsResult(
        working_graph=working_graph,
        overlays=overlays,
        blocked_edges_removed=len(edges_to_remove),
        active_zones=applicable,
    )


def select_area_origin_node(
    area_geom_wgs,
    disaster_geom_wgs,
    node_index: RoadGraphIndex,
    max_snap_distance_m: float = MAX_ORIGIN_SNAP_DISTANCE_M,
) -> tuple[SnappedPointInfo, bool, str]:
    """
    Select a defensible road-access origin node for an affected area.

    Strategy:
      1. Compute affected sub-polygon (area ∩ disaster) and a guaranteed-interior
         representative point inside the affected zone.
      2. Prefer active road nodes strictly inside the affected zone closest to
         that representative point.
      3. Otherwise prefer active road nodes inside the area polygon closest to
         the representative point.
      4. Fallback to snapping the representative point to the nearest active
         road node in the buffered network, validating snap distance.
    """
    area_geom_utm = project_wgs_to_utm(area_geom_wgs)
    try:
        affected_wgs = area_geom_wgs.intersection(disaster_geom_wgs)
    except Exception:
        affected_wgs = area_geom_wgs

    if affected_wgs is None or affected_wgs.is_empty:
        affected_wgs = area_geom_wgs

    # Prefer centroid if inside the geometry, else guaranteed-interior representative_point
    ref_pt_wgs = affected_wgs.centroid
    if not affected_wgs.covers(ref_pt_wgs):
        ref_pt_wgs = affected_wgs.representative_point()

    raw_lat = float(ref_pt_wgs.y)
    raw_lon = float(ref_pt_wgs.x)
    ref_pt_utm = point_to_utm(raw_lat, raw_lon)

    affected_utm = project_wgs_to_utm(affected_wgs)
    nodes_in_affected = node_index.nodes_within_polygon(affected_utm)
    if nodes_in_affected:
        best_nid, best_pt = min(
            nodes_in_affected,
            key=lambda item: float(ref_pt_utm.distance(item[1])),
        )
        snap_m = round(float(ref_pt_utm.distance(best_pt)), 2)
        s_lat, s_lon = node_index.node_coords_wgs[best_nid]
        return (
            SnappedPointInfo(
                raw_lat=round(raw_lat, 6),
                raw_lon=round(raw_lon, 6),
                snapped_lat=round(s_lat, 6),
                snapped_lon=round(s_lon, 6),
                node_id=int(best_nid),
                snap_distance_m=snap_m,
                selection_method="road_node_inside_affected_zone",
            ),
            True,
            "Origin selected from active road network inside affected disaster zone.",
        )

    nodes_in_area = node_index.nodes_within_polygon(area_geom_utm)
    if nodes_in_area:
        best_nid, best_pt = min(
            nodes_in_area,
            key=lambda item: float(ref_pt_utm.distance(item[1])),
        )
        snap_m = round(float(ref_pt_utm.distance(best_pt)), 2)
        s_lat, s_lon = node_index.node_coords_wgs[best_nid]
        return (
            SnappedPointInfo(
                raw_lat=round(raw_lat, 6),
                raw_lon=round(raw_lon, 6),
                snapped_lat=round(s_lat, 6),
                snapped_lon=round(s_lon, 6),
                node_id=int(best_nid),
                snap_distance_m=snap_m,
                selection_method="road_node_inside_area",
            ),
            True,
            "Origin selected from active road network inside the affected area polygon.",
        )

    # Nearest-road fallback within snap validation threshold
    best_nid, snap_m = node_index.nearest_node(raw_lat, raw_lon)
    if best_nid is None or snap_m is None:
        return (
            SnappedPointInfo(
                raw_lat=round(raw_lat, 6),
                raw_lon=round(raw_lon, 6),
                selection_method="no_active_road_nodes",
            ),
            False,
            "No active drivable road nodes available in the working graph.",
        )

    s_lat, s_lon = node_index.node_coords_wgs[best_nid]
    snap_info = SnappedPointInfo(
        raw_lat=round(raw_lat, 6),
        raw_lon=round(raw_lon, 6),
        snapped_lat=round(s_lat, 6),
        snapped_lon=round(s_lon, 6),
        node_id=int(best_nid),
        snap_distance_m=snap_m,
        selection_method="nearest_road_to_area_representative_point",
    )
    if snap_m > max_snap_distance_m:
        return (
            snap_info,
            False,
            f"Nearest accessible road node is {snap_m:.0f} m away (exceeds {max_snap_distance_m:.0f} m limit).",
        )
    return (
        snap_info,
        True,
        f"Origin snapped to nearest drivable road node ({snap_m:.1f} m away).",
    )


def snap_destination_node(
    lat: float,
    lon: float,
    node_index: RoadGraphIndex,
    max_snap_distance_m: float = MAX_DEST_SNAP_DISTANCE_M,
    blocked_zones: list[tuple[dict, Any, Any]] | None = None,
    base_node_index: RoadGraphIndex | None = None,
) -> tuple[SnappedPointInfo, bool, str]:
    """
    Snap a hospital or shelter coordinate to the nearest active road node.

    Blocked-zone safeguards (only applies to active blocked-road/exclusion zones,
    never the general disaster polygon):
      1. If the facility itself lies inside an active blocked/exclusion zone -> unreachable.
      2. If the snap connector from facility to candidate road node crosses an active
         blocked/exclusion zone -> unreachable (do not jump across a blockade).
      3. If the facility's pre-block road node lost all incident edges due to blocked
         roads and no open adjacent street exists without jumping >100 m farther -> unreachable.
    """
    dest_pt_wgs = Point(lon, lat)
    for row, _, prepared_poly in blocked_zones or []:
        if prepared_poly.covers(dest_pt_wgs):
            reason = row.get("reason") or f"Blocked zone #{row.get('id')}"
            return (
                SnappedPointInfo(
                    raw_lat=round(lat, 6),
                    raw_lon=round(lon, 6),
                    selection_method="blocked_exclusion_zone",
                ),
                False,
                f"Facility is located inside an active blocked-road / exclusion zone ({reason}).",
            )

    nid, snap_m = node_index.nearest_node(lat, lon)
    if nid is None or snap_m is None:
        return (
            SnappedPointInfo(
                raw_lat=round(lat, 6),
                raw_lon=round(lon, 6),
                selection_method="no_active_road_nodes",
            ),
            False,
            "No active road nodes available to snap facility location.",
        )

    s_lat, s_lon = node_index.node_coords_wgs[nid]
    info = SnappedPointInfo(
        raw_lat=round(lat, 6),
        raw_lon=round(lon, 6),
        snapped_lat=round(s_lat, 6),
        snapped_lon=round(s_lon, 6),
        node_id=int(nid),
        snap_distance_m=snap_m,
        selection_method="nearest_active_road_node",
    )

    access_connector = LineString([(lon, lat), (s_lon, s_lat)])
    for row, _, prepared_poly in blocked_zones or []:
        if prepared_poly.intersects(access_connector):
            reason = row.get("reason") or f"Blocked zone #{row.get('id')}"
            return (
                SnappedPointInfo(
                    raw_lat=round(lat, 6),
                    raw_lon=round(lon, 6),
                    selection_method="snap_crossed_blocked_zone",
                ),
                False,
                f"Facility road access is severed by active blocked-road / exclusion zone ({reason}); cannot snap across blocked zone.",
            )

    if base_node_index is not None:
        base_nid, base_snap_m = base_node_index.nearest_node(lat, lon)
        if (
            base_nid is not None
            and base_snap_m is not None
            and node_index.graph.degree(base_nid) == 0
            and nid != base_nid
            and snap_m > base_snap_m + 100.0
        ):
            return (
                SnappedPointInfo(
                    raw_lat=round(lat, 6),
                    raw_lon=round(lon, 6),
                    selection_method="access_road_isolated_by_blockade",
                ),
                False,
                (
                    f"Facility's direct road access (node {base_nid}, {base_snap_m:.1f} m away) "
                    f"was isolated by blocked roads; nearest remaining open road is {snap_m:.1f} m away."
                ),
            )

    if snap_m > max_snap_distance_m:
        return (
            info,
            False,
            f"Facility is {snap_m:.0f} m from the nearest drivable road (exceeds {max_snap_distance_m:.0f} m threshold).",
        )
    return info, True, f"Snapped to road node {nid} ({snap_m:.1f} m)."


def _extract_edge_coords_wgs(
    graph: nx.MultiDiGraph,
    u: int,
    v: int,
    data: dict[str, Any],
) -> list[list[float]]:
    """
    Extract ordered [[lon, lat], ...] coordinates for edge (u, v) along actual road geometry.
    Verifies direction from u -> v so concatenated GeoJSON LineStrings never jump backward.
    """
    u_lon = float(graph.nodes[u]["x"])
    u_lat = float(graph.nodes[u]["y"])
    v_lon = float(graph.nodes[v]["x"])
    v_lat = float(graph.nodes[v]["y"])

    geom = data.get("geometry")
    if geom is not None and hasattr(geom, "coords"):
        pts = [[float(x), float(y)] for x, y in geom.coords]
        if len(pts) >= 2:
            # Verify orientation: start should be closer to u than to v (or closer to u than end is)
            d_start_u = math.hypot(pts[0][0] - u_lon, pts[0][1] - u_lat)
            d_end_u = math.hypot(pts[-1][0] - u_lon, pts[-1][1] - u_lat)
            if d_end_u < d_start_u:
                pts.reverse()
            return pts

    return [[u_lon, u_lat], [v_lon, v_lat]]


def _normalize_str_attr(val: Any) -> list[str]:
    """Normalize OSM string-or-list road attribute (name / highway) into clean list."""
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        out = []
        for item in val:
            if item:
                out.append(str(item))
        return out
    text = str(val).strip()
    return [text] if text else []


def _assemble_route_from_node_path(
    graph: nx.MultiDiGraph,
    node_path: list[int],
    weight_fn=None,
) -> ComputedRoute:
    """Reconstruct GeoJSON LineString, road names, distance, and travel time from a node path."""
    if len(node_path) == 1:
        nid = node_path[0]
        lon = float(graph.nodes[nid]["x"])
        lat = float(graph.nodes[nid]["y"])
        return ComputedRoute(
            reachable=True,
            reason="Origin and destination snapped to the same road junction.",
            road_distance_km=0.0,
            estimated_travel_time_min=0.0,
            route_geojson={"type": "LineString", "coordinates": [[lon, lat], [lon, lat]]},
            road_names=[],
            highway_types=[],
            edge_count=0,
            node_path_length=1,
            node_path=node_path,
            edge_keys=[],
        )

    coords: list[list[float]] = []
    road_names: list[str] = []
    seen_names: set[str] = set()
    highway_types: list[str] = []
    seen_hwys: set[str] = set()
    edge_keys: list[tuple[int, int, int]] = []

    total_length_m = 0.0
    total_time_s = 0.0

    for idx in range(len(node_path) - 1):
        u = node_path[idx]
        v = node_path[idx + 1]
        edge_dict = graph.get_edge_data(u, v)
        if not edge_dict:
            return ComputedRoute(
                reachable=False,
                reason=f"Missing edge between road nodes {u} and {v}.",
            )

        best_k = min(
            edge_dict.keys(),
            key=lambda k: (
                weight_fn(u, v, k, edge_dict[k])
                if weight_fn is not None
                else float(edge_dict[k].get("travel_time", 1.0))
            ),
        )
        data = edge_dict[best_k]
        edge_keys.append((u, v, best_k))

        total_length_m += float(data.get("length", 0.0))
        total_time_s += float(data.get("travel_time", 0.0))

        for name in _normalize_str_attr(data.get("name")):
            if name not in seen_names:
                seen_names.add(name)
                road_names.append(name)

        for hwy in _normalize_str_attr(data.get("highway")):
            if hwy not in seen_hwys:
                seen_hwys.add(hwy)
                highway_types.append(hwy)

        seg_coords = _extract_edge_coords_wgs(graph, u, v, data)
        for pt in seg_coords:
            if not coords or (abs(coords[-1][0] - pt[0]) > 1e-9 or abs(coords[-1][1] - pt[1]) > 1e-9):
                coords.append(pt)

    return ComputedRoute(
        reachable=True,
        reason="Street-level road route computed via A* on local OSMnx network.",
        road_distance_km=round(total_length_m / 1000.0, 3),
        estimated_travel_time_min=round(total_time_s / 60.0, 2),
        route_geojson={"type": "LineString", "coordinates": coords},
        road_names=road_names,
        highway_types=highway_types,
        edge_count=len(edge_keys),
        node_path_length=len(node_path),
        node_path=node_path,
        edge_keys=edge_keys,
    )


def compute_street_route(
    graph: nx.MultiDiGraph,
    node_index: RoadGraphIndex,
    origin_node: int,
    dest_node: int,
    blocked_edges_removed: int = 0,
) -> ComputedRoute:
    """
    Compute the optimal street-level route from origin_node to dest_node
    using A* with an admissible UTM-distance / max-speed heuristic minimizing travel_time.
    Falls back to Dijkstra if A* encounters any edge-weight edge case.
    """
    if origin_node not in graph or dest_node not in graph:
        return ComputedRoute(
            reachable=False,
            reason="Origin or destination road node is not present in the active graph.",
        )

    def heuristic(u: int, v: int) -> float:
        return node_index.utm_distance_m(u, v) / _MAX_HEURISTIC_SPEED_MPS

    try:
        node_path = nx.astar_path(
            graph,
            origin_node,
            dest_node,
            heuristic=heuristic,
            weight="travel_time",
        )
        return _assemble_route_from_node_path(graph, node_path)
    except nx.NetworkXNoPath:
        if blocked_edges_removed > 0:
            return ComputedRoute(
                reachable=False,
                reason=(
                    "No drivable path exists between origin and facility "
                    f"(likely severed by {blocked_edges_removed} blocked road segment(s) "
                    "or one-way/disconnected street topology)."
                ),
            )
        return ComputedRoute(
            reachable=False,
            reason="Destination road node is disconnected from the area's drivable road component.",
        )
    except Exception as exc:
        # Safe Dijkstra fallback on travel_time
        try:
            node_path = nx.dijkstra_path(graph, origin_node, dest_node, weight="travel_time")
            return _assemble_route_from_node_path(graph, node_path)
        except nx.NetworkXNoPath:
            return ComputedRoute(
                reachable=False,
                reason="No drivable path exists between origin and destination.",
            )
        except Exception:
            return ComputedRoute(
                reachable=False,
                reason=f"Routing calculation failed: {exc}",
            )


def compute_alternative_route(
    graph: nx.MultiDiGraph,
    node_index: RoadGraphIndex,
    origin_node: int,
    dest_node: int,
    primary: ComputedRoute,
    penalty_factor: float = 3.5,
) -> ComputedRoute | None:
    """
    Attempt to compute an alternative street-level route by penalizing edges used
    in the primary route. Returns None if no distinct viable alternative exists.
    """
    if not primary.reachable or not primary.edge_keys or origin_node == dest_node:
        return None

    penalized_edges = set(primary.edge_keys)

    def penalized_weight(u: int, v: int, edge_attr_or_dict: dict[str, Any]) -> float:
        # In NetworkX MultiDiGraph, edge_attr_or_dict is {key: data_dict}
        best = float("inf")
        for k, data in edge_attr_or_dict.items():
            base_t = float(data.get("travel_time", 1.0))
            w = base_t * penalty_factor if (u, v, k) in penalized_edges else base_t
            if w < best:
                best = w
        return best

    def heuristic(u: int, v: int) -> float:
        return node_index.utm_distance_m(u, v) / _MAX_HEURISTIC_SPEED_MPS

    try:
        alt_path = nx.astar_path(
            graph,
            origin_node,
            dest_node,
            heuristic=heuristic,
            weight=penalized_weight,
        )
    except Exception:
        return None

    alt_route = _assemble_route_from_node_path(
        graph,
        alt_path,
        weight_fn=lambda u, v, k, data: (
            float(data.get("travel_time", 1.0)) * penalty_factor
            if (u, v, k) in penalized_edges
            else float(data.get("travel_time", 1.0))
        ),
    )
    if not alt_route.reachable or not alt_route.edge_keys:
        return None

    # Only return if genuinely distinct (<= 85% shared edges)
    alt_edge_set = set(alt_route.edge_keys)
    overlap = len(penalized_edges & alt_edge_set) / max(1, len(penalized_edges))
    if overlap > 0.85:
        return None
    return alt_route
