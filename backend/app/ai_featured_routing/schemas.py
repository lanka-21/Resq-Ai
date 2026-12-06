"""
Pydantic schemas for the AI-Featured Routing module.
Phase C: Only geographical areas are handled here.
"""

from datetime import date, datetime
from typing import Any
from pydantic import BaseModel, Field, ConfigDict, field_validator


# ============================================================
# INCOMING: Create a new area (frontend → backend)
# ============================================================
class AreaCreate(BaseModel):
    area_name: str = Field(..., min_length=1, max_length=150)
    total_houses: int = Field(..., ge=0)
    total_population: int = Field(..., ge=0)
    data_source: str | None = Field(default=None, max_length=255)
    last_updated: date | None = None

    # The polygon must be a GeoJSON geometry dict (Polygon or MultiPolygon)
    polygon_geojson: dict[str, Any]

    @field_validator("polygon_geojson")
    @classmethod
    def validate_polygon(cls, v: dict) -> dict:
        if not isinstance(v, dict):
            raise ValueError("polygon_geojson must be a dict")
        geom_type = v.get("type")
        if geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError("polygon_geojson.type must be 'Polygon' or 'MultiPolygon'")
        coords = v.get("coordinates")
        if not coords or not isinstance(coords, list):
            raise ValueError("polygon_geojson.coordinates must be a non-empty list")
        return v


# ============================================================
# OUTGOING: Return an area to the frontend (backend → frontend)
# ============================================================
class AreaResponse(BaseModel):
    id: int
    area_name: str
    total_houses: int
    total_population: int
    data_source: str | None
    last_updated: date | None
    polygon_geojson: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


    # ============================================================
# DISASTER INCIDENTS (Landslide + Earthquake)
# ============================================================

class DisasterCreate(BaseModel):
    incident_name: str = Field(..., min_length=1, max_length=255)
    disaster_type: str = Field(..., description="LANDSLIDE or EARTHQUAKE")
    description: str | None = None
    severity: str | None = Field(default=None, max_length=50)

    # Earthquake-specific
    magnitude: float | None = Field(default=None, ge=0, le=10)

    polygon_geojson: dict[str, Any]
    authority_remarks: str | None = None
    occurred_at: datetime | None = None

    @field_validator("disaster_type")
    @classmethod
    def validate_disaster_type(cls, v: str) -> str:
        v = v.upper().strip()
        if v not in ("LANDSLIDE", "EARTHQUAKE"):
            raise ValueError("disaster_type must be 'LANDSLIDE' or 'EARTHQUAKE'")
        return v

    @field_validator("polygon_geojson")
    @classmethod
    def validate_polygon(cls, v: dict) -> dict:
        if not isinstance(v, dict):
            raise ValueError("polygon_geojson must be a dict")
        if v.get("type") not in ("Polygon", "MultiPolygon"):
            raise ValueError("polygon_geojson.type must be 'Polygon' or 'MultiPolygon'")
        if not v.get("coordinates") or not isinstance(v["coordinates"], list):
            raise ValueError("polygon_geojson.coordinates must be a non-empty list")
        return v


class DisasterResponse(BaseModel):
    id: int
    incident_name: str
    disaster_type: str
    description: str | None
    severity: str | None
    magnitude: float | None
    polygon_geojson: dict[str, Any]
    status: str
    authority_remarks: str | None
    occurred_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# BLOCKED ROADS / OBSTACLE REGIONS
# ============================================================

class BlockedRoadCreate(BaseModel):
    disaster_id: int | None = None
    polygon_geojson: dict[str, Any]
    reason: str | None = Field(default=None, max_length=255)

    @field_validator("polygon_geojson")
    @classmethod
    def validate_polygon(cls, v: dict) -> dict:
        if not isinstance(v, dict):
            raise ValueError("polygon_geojson must be a dict")
        if v.get("type") not in ("Polygon", "MultiPolygon"):
            raise ValueError("polygon_geojson.type must be 'Polygon' or 'MultiPolygon'")
        if not v.get("coordinates") or not isinstance(v["coordinates"], list):
            raise ValueError("polygon_geojson.coordinates must be a non-empty list")
        return v


class BlockedRoadResponse(BaseModel):
    id: int
    disaster_id: int | None
    polygon_geojson: dict[str, Any]
    reason: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


    # ============================================================
# IMPACT ASSESSMENT (Phase E)
# ============================================================

class ImpactAssessmentRequest(BaseModel):
    """Request to assess the impact of a specific disaster on all saved areas."""
    disaster_id: int = Field(..., ge=1, description="ID of the disaster to assess")


class AreaImpactResult(BaseModel):
    """
    Impact on a single geographical area.
    All counts are ESTIMATES based on uniform population distribution.
    """
    area_id: int
    area_name: str
    total_houses: int
    total_population: int

    # Geometry
    area_sqm: float = Field(..., description="Total area of the polygon in square meters (UTM 43N)")
    intersection_sqm: float = Field(..., description="Overlap area in square meters")
    intersection_percentage: float = Field(..., description="Overlap percentage (0-100), 2 decimal places")

    # Estimates (rounded to whole numbers)
    estimated_affected_houses: int
    estimated_affected_population: int

    # Diagnostics
    is_estimate: bool = True
    notes: str | None = None


class ImpactAssessmentResponse(BaseModel):
    """
    Full impact assessment response for a single disaster.
    """
    disaster_id: int
    incident_name: str
    disaster_type: str

    # Summary
    total_areas_checked: int
    intersecting_areas_count: int
    total_estimated_affected_houses: int
    total_estimated_affected_population: int

    # Per-area breakdown
    results: list[AreaImpactResult]

    # Global disclaimer
    methodology_note: str
    assumptions_note: str


    # ============================================================
# RESOURCE ESTIMATION (Phase F)
# ============================================================

class ResourceEstimateRequest(BaseModel):
    """Request to estimate resources needed for a disaster's affected population."""
    disaster_id: int = Field(..., ge=1, description="ID of the disaster")


class ResourceEstimateResponse(BaseModel):
    """
    Estimated resource requirements based on affected population.
    All values are ESTIMATES derived from configurable assumptions.
    No hospital or shelter is assigned in this phase.
    """
    disaster_id: int
    incident_name: str
    disaster_type: str

    # Inputs used for calculation (so the calculation is verifiable)
    affected_population: int
    affected_houses: int

    # Estimated demand (rounded up — you cannot provide half a bed)
    general_beds_needed: int
    icu_beds_needed: int
    ambulances_needed: int
    medical_staff_needed: int
    shelter_capacity_needed: int

    # Assumptions displayed to the user (all in percentages / ratios)
    assumptions: dict

    # Methodology + disclaimer
    methodology_note: str
    assumptions_note: str