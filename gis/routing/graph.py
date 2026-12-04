
"""Validated road-network model for ResQAI."""
from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Dict, List, Literal, Optional

CostMetric = Literal["distance_km", "travel_time_min"]


@dataclass(frozen=True)
class RoadNode:
    node_id: str
    latitude: float
    longitude: float
    name: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.node_id:
            raise ValueError("node_id must not be empty")
        if not (-90 <= self.latitude <= 90):
            raise ValueError(f"Invalid latitude for node {self.node_id}")
        if not (-180 <= self.longitude <= 180):
            raise ValueError(f"Invalid longitude for node {self.node_id}")


@dataclass(frozen=True)
class RoadEdge:
    from_node: str
    to_node: str
    distance_km: float
    travel_time_min: float
    blocked: bool = False
    road_id: Optional[str] = None
    is_bidirectional: Optional[bool] = None
    geometry: tuple[tuple[float, float], ...] = ()

    def __post_init__(self) -> None:
        if self.from_node == self.to_node:
            raise ValueError("Self-loop road edges are not supported")
        for name, value in (
            ("distance_km", self.distance_km),
            ("travel_time_min", self.travel_time_min),
        ):
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")


@dataclass
class RoadNetwork:
    nodes: Dict[str, RoadNode] = field(default_factory=dict)
    edges: List[RoadEdge] = field(default_factory=list)
    bidirectional: bool = True

    def add_node(self, node: RoadNode) -> None:
        if node.node_id in self.nodes:
            raise ValueError(f"Duplicate node_id: {node.node_id}")
        self.nodes[node.node_id] = node

    def add_edge(self, edge: RoadEdge) -> None:
        if edge.from_node not in self.nodes or edge.to_node not in self.nodes:
            raise ValueError(
                f"Both edge endpoints must exist: {edge.from_node} -> {edge.to_node}"
            )
        self.edges.append(edge)

    def adjacency(self, metric: CostMetric) -> Dict[str, List[tuple[str, float]]]:
        if metric not in ("distance_km", "travel_time_min"):
            raise ValueError(f"Unsupported cost metric: {metric}")

        graph: Dict[str, List[tuple[str, float]]] = {
            node_id: [] for node_id in self.nodes
        }

        for edge in self.edges:
            if edge.blocked:
                continue

            cost = getattr(edge, metric)
            graph[edge.from_node].append((edge.to_node, cost))

            is_bidir = (
                self.bidirectional
                if edge.is_bidirectional is None
                else edge.is_bidirectional
            )

            if is_bidir:
                graph[edge.to_node].append((edge.from_node, cost))

        return graph

    def adjacency_with_edge_indices(
        self, metric: CostMetric
    ) -> Dict[str, List[tuple[str, float, int]]]:
        """Return neighbors with the exact RoadNetwork.edges index."""
        if metric not in ("distance_km", "travel_time_min"):
            raise ValueError(f"Unsupported cost metric: {metric}")

        graph: Dict[str, List[tuple[str, float, int]]] = {
            node_id: [] for node_id in self.nodes
        }

        for edge_index, edge in enumerate(self.edges):
            if edge.blocked:
                continue

            cost = getattr(edge, metric)
            graph[edge.from_node].append(
                (edge.to_node, cost, edge_index)
            )

            is_bidir = (
                self.bidirectional
                if edge.is_bidirectional is None
                else edge.is_bidirectional
            )

            if is_bidir:
                graph[edge.to_node].append(
                    (edge.from_node, cost, edge_index)
                )

        return graph

    def set_road_blocked(self, road_id: str, blocked: bool = True) -> int:
        """Update every edge matching road_id; returns number of edges updated."""
        changed = 0
        updated = []

        for edge in self.edges:
            if edge.road_id == road_id:
                updated.append(
                    RoadEdge(
                        edge.from_node,
                        edge.to_node,
                        edge.distance_km,
                        edge.travel_time_min,
                        blocked,
                        edge.road_id,
                        edge.is_bidirectional,
                        edge.geometry,
                    )
                )
                changed += 1
            else:
                updated.append(edge)

        self.edges = updated
        return changed
