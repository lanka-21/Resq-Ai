"""
Pydantic schemas for AI-Featured Routing — Final Phase: Advanced GIS Road-Network Routing.

Strictly isolated inside backend/app/ai_featured_routing/.
Consumes Phase E (impact), Phase G (approved facilities), and Phase H (allocations)
without modifying any prior phase schemas or logic.
"""

from typing import Any, Literal
from pydantic import BaseModel, Field


class GisRouteRequest(BaseModel):
    """Request to compute street-level GIS routes for a disaster's Phase H allocations."""
    disaster_id: int = Field(..., ge=1, description="ID of the disaster to route for")
    buffer_meters: float = Field(
        default=1500.0,
        ge=200.0,
        le=5000.0,
        description="Surrounding road-network buffer around saved areas in meters (default 1.5 km)",
    )
    include_alternative_paths: bool = Field(
        default=False,
        description="If true, compute a penalized alternative road route when available",
    )
    force_refresh_network: bool = Field(
        default=False,
        description="If true, bypass local GraphML cache and re-download the area OSMnx graph",
    )


class AllocatedResourceItem(BaseModel):
    """One resource type allocated to a facility for an affected area (from Phase H)."""
    resource_type: str
    allocated_quantity: int = Field(..., ge=0)
    facility_capacity_before: int = Field(..., ge=0)
    facility_capacity_after: int = Field(..., ge=0)


class SnappedPointInfo(BaseModel):
    """Details of how an origin or destination coordinate snapped to the OSMnx road graph."""
    raw_lat: float
    raw_lon: float
    snapped_lat: float | None = None
    snapped_lon: float | None = None
    node_id: int | None = None
    snap_distance_m: float | None = None
    selection_method: str | None = None


class FacilityRouteResult(BaseModel):
    """
    Street-level GIS routing result for one consolidated Phase H assigned facility
    serving one affected area.
    """
    facility_id: int
    facility_name: str
    facility_type: Literal["hospital", "shelter"]
    latitude: float | None = None
    longitude: float | None = None
    phase_h_distance_km: float = Field(..., ge=0)

    allocated_resources: list[AllocatedResourceItem] = Field(default_factory=list)
    total_allocated_units: int = Field(..., ge=0)

    status: Literal["routed", "excluded_out_of_coverage", "unreachable"]
    status_reason: str

    road_distance_km: float | None = None
    estimated_travel_time_min: float | None = None
    route_geojson: dict[str, Any] | None = None

    alternative_route_geojson: dict[str, Any] | None = None
    alternative_distance_km: float | None = None
    alternative_travel_time_min: float | None = None

    road_names: list[str] = Field(default_factory=list)
    highway_types: list[str] = Field(default_factory=list)
    edge_count: int = 0
    node_path_length: int = 0

    origin_snap: SnappedPointInfo | None = None
    destination_snap: SnappedPointInfo | None = None


class AreaGisRoutingResult(BaseModel):
    """All street-level GIS routes originating from one affected geographical area."""
    area_id: int
    area_name: str
    intersection_percentage: float
    estimated_affected_population: int
    estimated_affected_houses: int
    area_polygon_geojson: dict[str, Any] | None = None
    origin_point: SnappedPointInfo | None = None
    routes: list[FacilityRouteResult] = Field(default_factory=list)
    routed_count: int = 0
    excluded_count: int = 0
    unreachable_count: int = 0


class BlockedRoadOverlay(BaseModel):
    """Saved blocked-road / obstacle polygon applied to the routing graph."""
    id: int
    disaster_id: int | None = None
    reason: str | None = None
    polygon_geojson: dict[str, Any]
    edges_blocked_count: int = 0


class NetworkCoverageSummary(BaseModel):
    """Metadata describing the local OSMnx road network built for the saved areas."""
    areas_included: list[str] = Field(default_factory=list)
    buffer_meters: float
    coverage_polygon_geojson: dict[str, Any] | None = None
    cache_hit: bool
    cache_file: str
    node_count: int
    edge_count: int
    total_road_length_km: float
    blocked_edges_removed: int = 0


class GisRoutingSummary(BaseModel):
    """Aggregate counts and metrics for the GIS routing run."""
    areas_affected: int
    total_facility_assignments: int
    routed_count: int
    excluded_out_of_coverage_count: int
    unreachable_count: int
    total_road_distance_km: float
    avg_travel_time_min: float | None = None


class GisRouteResponse(BaseModel):
    """Complete GIS road-network routing response for a disaster."""
    disaster_id: int
    incident_name: str
    disaster_type: str
    disaster_severity: str | None = None
    disaster_magnitude: float | None = None
    disaster_polygon_geojson: dict[str, Any]
    network: NetworkCoverageSummary
    blocked_roads: list[BlockedRoadOverlay] = Field(default_factory=list)
    areas: list[AreaGisRoutingResult] = Field(default_factory=list)
    summary: GisRoutingSummary
    methodology_note: str
    limitation_notes: list[str] = Field(default_factory=list)
