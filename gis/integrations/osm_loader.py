
"""OpenStreetMap integration for the ResQAI road network."""

from __future__ import annotations

import logging
import os
import random
import time
from typing import Callable, Optional, TypeVar

import osmnx as ox

from gis.integrations.location_mapper import haversine_distance_m
from gis.routing.graph import RoadEdge, RoadNetwork, RoadNode

logger = logging.getLogger(__name__)

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api",
    "https://overpass.kumi.systems/api",
    "https://maps.mail.ru/osm/tools/overpass/api",
)
OVERPASS_TIMEOUT_SEC = 15
DEFAULT_CONNECT_TIMEOUT_SEC = 5.0
DEFAULT_READ_TIMEOUT_SEC = 15.0
DEFAULT_MAX_RETRIES = 1
MAX_ALLOWED_RETRIES = 3
DEFAULT_BACKOFF_BASE_SEC = 0.5

T = TypeVar("T")


class OSMUnavailableError(RuntimeError):
    """Raised when OpenStreetMap Overpass endpoints are unreachable or time out."""


def get_overpass_config() -> dict:
    """Read Overpass endpoint, timeout, and bounded retry settings from environment."""
    primary_env = os.getenv("RESQAI_OVERPASS_URL", "").strip()
    fallback_env = os.getenv("RESQAI_OVERPASS_FALLBACK_URLS", "").strip()

    if primary_env:
        endpoints = [primary_env]
    else:
        endpoints = [OVERPASS_ENDPOINTS[0]]

    if fallback_env:
        fallbacks = [u.strip() for u in fallback_env.split(",") if u.strip()]
    else:
        fallbacks = list(OVERPASS_ENDPOINTS[1:])

    for fb in fallbacks:
        if fb not in endpoints:
            endpoints.append(fb)

    def _float_env(name: str, default: float, minimum: float = 0.1) -> float:
        raw = os.getenv(name, "").strip()
        if not raw:
            return default
        try:
            return max(minimum, float(raw))
        except ValueError:
            return default

    def _int_env(
        name: str,
        default: int,
        minimum: int = 0,
        maximum: int = MAX_ALLOWED_RETRIES,
    ) -> int:
        raw = os.getenv(name, "").strip()
        if not raw:
            return default
        try:
            return min(maximum, max(minimum, int(raw)))
        except ValueError:
            return default

    connect_timeout = _float_env(
        "RESQAI_OVERPASS_CONNECT_TIMEOUT",
        DEFAULT_CONNECT_TIMEOUT_SEC,
    )
    read_timeout = _float_env(
        "RESQAI_OVERPASS_READ_TIMEOUT",
        DEFAULT_READ_TIMEOUT_SEC,
    )
    max_retries = _int_env(
        "RESQAI_OVERPASS_MAX_RETRIES",
        DEFAULT_MAX_RETRIES,
    )
    backoff_base = _float_env(
        "RESQAI_OVERPASS_BACKOFF_BASE",
        DEFAULT_BACKOFF_BASE_SEC,
        minimum=0.0,
    )

    return {
        "endpoints": tuple(endpoints),
        "connect_timeout": connect_timeout,
        "read_timeout": read_timeout,
        "max_retries": max_retries,
        "backoff_base": backoff_base,
    }


def run_overpass_with_resilience(
    query_fn: Callable[[], T],
    *,
    cache_dir: Optional[str] = "data/osm_cache",
    operation_name: str = "osm_query",
    location_label: str = "",
) -> T:
    """Execute an OSMnx Overpass query with cache-first lookup, failover, and bounded backoff."""
    config = get_overpass_config()
    endpoints = config["endpoints"]
    connect_timeout = config["connect_timeout"]
    read_timeout = config["read_timeout"]
    max_retries = config["max_retries"]
    backoff_base = config["backoff_base"]

    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        ox.settings.use_cache = True
        ox.settings.cache_folder = cache_dir

    prev_url = getattr(ox.settings, "overpass_url", None)
    prev_timeout = getattr(ox.settings, "requests_timeout", 180)
    prev_overpass_settings = getattr(
        ox.settings,
        "overpass_settings",
        "[out:json][timeout:{timeout}]{maxsize}",
    )
    prev_rate_limit = getattr(ox.settings, "overpass_rate_limit", True)
    prev_cache_only = getattr(ox.settings, "cache_only_mode", False)

    last_exc: Exception | None = None

    try:
        ox.settings.overpass_rate_limit = False

        # 1. Cache-first lookup across configured endpoints (no network calls).
        if cache_dir:
            ox.settings.cache_only_mode = True

            for endpoint in endpoints:
                ox.settings.overpass_url = endpoint
                started = time.perf_counter()

                try:
                    result = query_fn()
                    elapsed_ms = (time.perf_counter() - started) * 1000.0

                    logger.info(
                        "OSM cache hit operation=%s location=%s provider=%s duration_ms=%.1f",
                        operation_name,
                        location_label,
                        endpoint,
                        elapsed_ms,
                    )
                    return result

                except Exception:
                    continue

            logger.info(
                "OSM cache miss operation=%s location=%s; querying live Overpass providers",
                operation_name,
                location_label,
            )

        # 2. Live Overpass requests: failover across endpoints, then bounded exponential backoff + jitter.
        ox.settings.cache_only_mode = False
        ox.settings.requests_timeout = (connect_timeout, read_timeout)
        ox.settings.overpass_settings = (
            f"[out:json][timeout:{int(max(1, read_timeout))}]{{maxsize}}"
        )

        for retry_round in range(max_retries + 1):
            if retry_round > 0 and backoff_base > 0:
                delay = (
                    backoff_base * (2 ** (retry_round - 1))
                    + random.uniform(0.0, backoff_base * 0.5)
                )

                logger.info(
                    "OSM retry backoff operation=%s round=%d delay_s=%.2f",
                    operation_name,
                    retry_round,
                    delay,
                )
                time.sleep(delay)

            for endpoint in endpoints:
                ox.settings.overpass_url = endpoint
                started = time.perf_counter()

                try:
                    result = query_fn()
                    elapsed_ms = (time.perf_counter() - started) * 1000.0

                    logger.info(
                        "OSM live success operation=%s location=%s provider=%s round=%d duration_ms=%.1f",
                        operation_name,
                        location_label,
                        endpoint,
                        retry_round,
                        elapsed_ms,
                    )
                    return result

                except Exception as exc:
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    last_exc = exc

                    logger.warning(
                        "OSM provider failed operation=%s location=%s provider=%s round=%d duration_ms=%.1f error=%s: %s",
                        operation_name,
                        location_label,
                        endpoint,
                        retry_round,
                        elapsed_ms,
                        type(exc).__name__,
                        exc,
                    )

        raise OSMUnavailableError(
            f"OpenStreetMap road network unavailable {location_label} "
            f"after trying {len(endpoints)} Overpass endpoints "
            f"({max_retries + 1} rounds): {last_exc}"
        ) from last_exc

    finally:
        if prev_url is not None:
            ox.settings.overpass_url = prev_url

        ox.settings.requests_timeout = prev_timeout
        ox.settings.overpass_settings = prev_overpass_settings
        ox.settings.overpass_rate_limit = prev_rate_limit
        ox.settings.cache_only_mode = prev_cache_only


def load_osm_road_network(
    latitude: float,
    longitude: float,
    radius_m: int = 2000,
    network_type: str = "drive",
    fallback_speed_kmh: float = 30.0,
    cache_dir: Optional[str] = "data/osm_cache",
) -> RoadNetwork:
    """
    Download an OSM road network and convert it into ResQAI's RoadNetwork.
    """

    if not (-90 <= latitude <= 90):
        raise ValueError("Invalid latitude")

    if not (-180 <= longitude <= 180):
        raise ValueError("Invalid longitude")

    if radius_m <= 0:
        raise ValueError("radius_m must be positive")

    if fallback_speed_kmh <= 0:
        raise ValueError("fallback_speed_kmh must be positive")

    graph = run_overpass_with_resilience(
        lambda: ox.graph_from_point(
            (latitude, longitude),
            dist=radius_m,
            network_type=network_type,
            simplify=True,
        ),
        cache_dir=cache_dir,
        operation_name="graph_from_point",
        location_label=f"near ({latitude:.4f}, {longitude:.4f})",
    )

    # Calculate edge lengths and estimated travel times.
    graph = ox.add_edge_speeds(
        graph,
        fallback=fallback_speed_kmh,
    )
    graph = ox.add_edge_travel_times(graph)

    road_network = RoadNetwork()

    # Convert OSM nodes into ResQAI RoadNode objects.
    for node_id, data in graph.nodes(data=True):
        road_network.add_node(
            RoadNode(
                node_id=str(node_id),
                latitude=float(data["y"]),
                longitude=float(data["x"]),
                name=str(data.get("name", "")) or None,
            )
        )

    # Verify the loaded/cached network actually covers the requested coordinates.
    if road_network.nodes:
        min_dist_m = min(
            haversine_distance_m(
                latitude,
                longitude,
                node.latitude,
                node.longitude,
            )
            for node in road_network.nodes.values()
        )

        if min_dist_m > max(float(radius_m) * 1.5, 5_000.0):
            raise ValueError(
                f"Loaded OSM network does not cover ({latitude:.4f}, {longitude:.4f}); "
                f"nearest node is {min_dist_m:.0f} m away."
            )

    # Convert OSM edges into ResQAI RoadEdge objects.
    for from_node, to_node, key, data in graph.edges(keys=True, data=True):
        # Ignore self-loop edges because RoadNetwork does not support them.
        if from_node == to_node:
            continue

        distance_m = float(data.get("length", 0.0))
        travel_time_seconds = float(data.get("travel_time", 0.0))

        distance_km = distance_m / 1000.0
        travel_time_min = travel_time_seconds / 60.0

        # A way ID alone is not unique: one OSM way can contain many edges.
        # Include the canonical endpoint pair so each physical segment has a
        # stable identifier. Canonical endpoints also let a closure affect the
        # reverse-direction edge when OSMnx represents it separately.
        raw_osmid = data.get("osmid")

        if isinstance(raw_osmid, (list, tuple, set)):
            way_id = ",".join(sorted(str(value) for value in raw_osmid))
        elif raw_osmid is None:
            way_id = f"unknown-key-{key}"
        else:
            way_id = str(raw_osmid)

        endpoint_a, endpoint_b = sorted(
            (str(from_node), str(to_node))
        )
        road_id = f"osm:{way_id}:{endpoint_a}:{endpoint_b}"

        # Preserve detailed OSM road geometry.
        osm_geometry = data.get("geometry")

        if osm_geometry is not None:
            geometry = tuple(
                (float(lat), float(lon))
                for lon, lat in osm_geometry.coords
            )
        else:
            # Fallback to the two endpoint coordinates.
            geometry = (
                (
                    road_network.nodes[str(from_node)].latitude,
                    road_network.nodes[str(from_node)].longitude,
                ),
                (
                    road_network.nodes[str(to_node)].latitude,
                    road_network.nodes[str(to_node)].longitude,
                ),
            )

        road_network.add_edge(
            RoadEdge(
                from_node=str(from_node),
                to_node=str(to_node),
                distance_km=distance_km,
                travel_time_min=travel_time_min,
                blocked=False,
                road_id=road_id,
                is_bidirectional=False,
                geometry=geometry,
            )
        )

    return road_network
