
"""A* pathfinding with an admissible geographic heuristic."""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .graph import CostMetric, RoadNetwork


@dataclass(frozen=True)
class RouteResult:
    found: bool
    path: List[str]
    total_cost: float
    metric: CostMetric
    message: str = ""
    edge_indices: List[int] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "found": self.found,
            "path": self.path,
            "total_cost": round(self.total_cost, 6) if self.found else None,
            "metric": self.metric,
            "message": self.message,
            "edge_indices": self.edge_indices,
        }


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in km. Coordinates are (latitude, longitude)."""
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    value = min(1.0, max(0.0, value))
    return 6371.0088 * 2 * math.atan2(
        math.sqrt(value), math.sqrt(1 - value)
    )


def astar_route(
    network: RoadNetwork,
    start: str,
    goal: str,
    metric: CostMetric = "travel_time_min",
    max_speed_kmh: float = 130.0,
) -> RouteResult:
    """Find a minimum-cost path using A*."""

    if start not in network.nodes:
        raise ValueError(f"Unknown start node: {start}")
    if goal not in network.nodes:
        raise ValueError(f"Unknown goal node: {goal}")
    if metric not in ("distance_km", "travel_time_min"):
        raise ValueError(f"Unsupported metric: {metric}")
    if max_speed_kmh <= 0:
        raise ValueError("max_speed_kmh must be positive")

    if start == goal:
        return RouteResult(
            True, [start], 0.0, metric, "Start and goal are identical."
        )

    graph = network.adjacency_with_edge_indices(metric)
    goal_node = network.nodes[goal]

    def heuristic(node_id: str) -> float:
        node = network.nodes[node_id]
        straight_km = haversine_km(
            (node.latitude, node.longitude),
            (goal_node.latitude, goal_node.longitude),
        )
        if metric == "distance_km":
            return straight_km
        return (straight_km / max_speed_kmh) * 60.0

    open_heap = [(heuristic(start), 0.0, start)]
    best_cost: Dict[str, float] = {start: 0.0}
    parent: Dict[str, Optional[str]] = {start: None}
    parent_edge: Dict[str, Optional[int]] = {start: None}
    closed = set()

    while open_heap:
        _, cost_so_far, current = heapq.heappop(open_heap)

        if cost_so_far > best_cost.get(current, math.inf):
            continue
        if current in closed:
            continue

        if current == goal:
            path = []
            edge_indices = []
            node: Optional[str] = goal

            while node is not None:
                path.append(node)
                selected_edge = parent_edge[node]

                if selected_edge is not None:
                    edge_indices.append(selected_edge)

                node = parent[node]

            path.reverse()
            edge_indices.reverse()

            return RouteResult(
                True,
                path,
                best_cost[goal],
                metric,
                "Route found.",
                edge_indices,
            )

        closed.add(current)

        for neighbor, edge_cost, edge_index in graph[current]:
            candidate = best_cost[current] + edge_cost

            if candidate < best_cost.get(neighbor, math.inf):
                best_cost[neighbor] = candidate
                parent[neighbor] = current
                parent_edge[neighbor] = edge_index
                closed.discard(neighbor)

                heapq.heappush(
                    open_heap,
                    (candidate + heuristic(neighbor), candidate, neighbor),
                )

    return RouteResult(
        False,
        [],
        math.inf,
        metric,
        "No available route between the requested nodes.",
    )
