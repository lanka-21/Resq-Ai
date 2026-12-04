
"""Map ResQAI locations to their nearest OpenStreetMap road nodes."""

from __future__ import annotations

from math import asin, cos, isfinite, radians, sin, sqrt
from typing import Any

from gis.routing.graph import RoadNetwork

EARTH_RADIUS_M = 6_371_000.0


def haversine_distance_m(lat1, lon1, lat2, lon2):
    """Calculate straight-line distance between two coordinates."""
    lat1, lon1, lat2, lon2 = map(
        radians, (lat1, lon1, lat2, lon2)
    )

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    return 2 * EARTH_RADIUS_M * asin(sqrt(min(1.0, a)))


def map_locations_to_osm_nodes(
    locations: list[dict[str, Any]],
    network: RoadNetwork,
    max_snap_distance_m: float | None = None,
    mark_out_of_range: bool = False,
) -> list[dict[str, Any]]:

    if not network.nodes:
        raise ValueError("OSM road network is empty")

    if max_snap_distance_m is not None:
        if not isfinite(max_snap_distance_m) or max_snap_distance_m <= 0:
            raise ValueError("Maximum snap distance must be positive")

    mapped_locations = []
    seen_ids = set()

    for location in locations:
        location_id = location.get("location_id")

        if not location_id:
            raise ValueError("Missing location_id")

        if location_id in seen_ids:
            raise ValueError(f"Duplicate location_id: {location_id}")

        seen_ids.add(location_id)

        try:
            latitude = float(location["latitude"])
            longitude = float(location["longitude"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(
                f"Invalid coordinates for location {location_id}"
            ) from None

        if (
            not isfinite(latitude)
            or not isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            raise ValueError(f"Invalid coordinates for {location_id}")

        nearest_node = None
        nearest_distance = float("inf")

        for node in network.nodes.values():
            distance = haversine_distance_m(
                latitude,
                longitude,
                node.latitude,
                node.longitude,
            )

            if distance < nearest_distance:
                nearest_distance = distance
                nearest_node = node

        if nearest_node is None:
            raise ValueError(f"No OSM node found for {location_id}")

        out_of_range = (
            max_snap_distance_m is not None
            and nearest_distance > max_snap_distance_m
        )

        if out_of_range and not mark_out_of_range:
            raise ValueError(
                f"{location_id} is {nearest_distance:.2f} m "
                f"from the nearest OSM node"
            )

        mapped = dict(location)
        mapped["simulated_node_id"] = location.get("node_id")
        mapped["osm_snap_distance_m"] = round(nearest_distance, 2)

        if out_of_range:
            mapped["node_id"] = None
            mapped["osm_reachable"] = False
            mapped["reachability_reason"] = (
                f"{location_id} is {nearest_distance:.2f} m from nearest OSM node "
                f"(exceeds max_snap_distance_m={max_snap_distance_m:.2f} m)"
            )
        else:
            mapped["node_id"] = str(nearest_node.node_id)
            mapped["osm_reachable"] = True

        mapped_locations.append(mapped)

    return mapped_locations
