
"""Build Leaflet-ready route geometry from selected OSM road edges."""

from __future__ import annotations

from gis.routing.graph import RoadNetwork


def get_osm_route_geometry(
    path: list[str],
    edge_indices: list[int],
    network: RoadNetwork,
) -> list[dict[str, float]]:
    """Build an ordered Leaflet-ready coordinate list from OSM edge geometry."""

    if not path:
        return []

    if len(path) == 1:
        node = network.nodes[path[0]]
        return [{
            "latitude": float(node.latitude),
            "longitude": float(node.longitude),
        }]

    coordinates: list[dict[str, float]] = []

    if len(edge_indices) != len(path) - 1:
        raise ValueError(
            "A* route must contain exactly one selected edge index per path segment"
        )

    for segment_index, (from_node, to_node) in enumerate(zip(path, path[1:])):
        edge_index = edge_indices[segment_index]

        if edge_index < 0 or edge_index >= len(network.edges):
            raise ValueError(f"Invalid selected edge index: {edge_index}")

        edge = network.edges[edge_index]

        if edge.blocked:
            raise ValueError(f"Selected route edge {edge_index} is blocked")

        if edge.from_node == from_node and edge.to_node == to_node:
            reverse = False
        elif (
            edge.from_node == to_node
            and edge.to_node == from_node
            and (
                network.bidirectional
                if edge.is_bidirectional is None
                else edge.is_bidirectional
            )
        ):
            reverse = True
        else:
            raise ValueError(
                f"Selected edge {edge_index} does not connect "
                f"{from_node} -> {to_node}"
            )

        segment = list(edge.geometry or ())

        if reverse:
            segment.reverse()

        if not segment:
            start = network.nodes[from_node]
            end = network.nodes[to_node]

            segment = [
                (float(start.latitude), float(start.longitude)),
                (float(end.latitude), float(end.longitude)),
            ]

        for latitude, longitude in segment:
            point = {
                "latitude": float(latitude),
                "longitude": float(longitude),
            }

            if not coordinates or coordinates[-1] != point:
                coordinates.append(point)

    return coordinates
