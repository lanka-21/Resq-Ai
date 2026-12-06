"""
Pydantic schemas for Phase H — Per-area resource allocation.

Matches Phase E per-area impact data + Phase F formulas against real
approved hospitals and shelters in the database.

This file is pure schema — no logic. It defines:
  - What the request looks like (disaster_id)
  - What the response looks like (per-area allocations, per-resource breakdowns)

Phase H does NOT modify Phase E or Phase F.
Phase H does NOT write to the database.
"""

from typing import Literal
from pydantic import BaseModel, Field


# ============================================================
# TYPE ALIASES (strict — prevents typos in the response)
# ============================================================

ResourceType = Literal[
    "general_beds",
    "icu_beds",
    "ambulances",
    "medical_staff",
    "shelter_spots",
]

FacilityType = Literal["hospital", "shelter"]


# ============================================================
# INPUT
# ============================================================

class AllocationRequest(BaseModel):
    """Request to allocate resources for a specific disaster."""
    disaster_id: int = Field(
        ...,
        ge=1,
        description="ID of the disaster to allocate for",
    )


# ============================================================
# OUTPUT — ONE FACILITY'S CONTRIBUTION TO ONE AREA'S RESOURCE NEED
# ============================================================

class FacilityAllocation(BaseModel):
    """One facility's contribution to one area's specific resource need."""
    facility_id: int = Field(
        ...,
        ge=1,
        description="Hospital or shelter ID from the database",
    )
    facility_name: str = Field(
        ...,
        min_length=1,
        description="Name of the facility",
    )
    facility_type: FacilityType = Field(
        ...,
        description="'hospital' or 'shelter'",
    )
    distance_km: float = Field(
        ...,
        ge=0,
        description="Distance from the affected area's centroid to the facility, in km (UTM 43N)",
    )
    allocated_quantity: int = Field(
        ...,
        ge=0,
        description="Units allocated by this facility to this area (≥0). May be 0 if capacity ran out.",
    )
    facility_capacity_before: int = Field(
        ...,
        ge=0,
        description="The facility's available capacity BEFORE this allocation",
    )
    facility_capacity_after: int = Field(
        ...,
        ge=0,
        description="The facility's remaining available capacity AFTER this allocation",
    )


# ============================================================
# OUTPUT — ONE RESOURCE TYPE FOR ONE AREA
# ============================================================

class ResourceAllocationRow(BaseModel):
    """
    One resource type for one area (e.g., 'general beds for AREA-4').

    Required vs Available vs Allocated vs Shortage:
      required  = what the area needs (from Phase F formula applied to its affected population)
      available = total across all approved facilities AT allocation time
      allocated = sum of successful allocations across facilities
      shortage  = max(0, required - allocated)
    """
    resource_type: ResourceType = Field(
        ...,
        description="One of: general_beds, icu_beds, ambulances, medical_staff, shelter_spots",
    )
    required: int = Field(
        ...,
        ge=0,
        description="Quantity required by this area (from Phase F formula)",
    )
    available: int = Field(
        ...,
        ge=0,
        description="Total available across all approved facilities at allocation time",
    )
    allocated: int = Field(
        ...,
        ge=0,
        description="Sum of successful allocations from facilities",
    )
    shortage: int = Field(
        ...,
        ge=0,
        description="max(0, required - allocated). Quantity still not covered.",
    )
    allocations: list[FacilityAllocation] = Field(
        default_factory=list,
        description="Per-facility breakdown of this resource's allocation",
    )


# ============================================================
# OUTPUT — FULL ALLOCATION RESULT FOR ONE AFFECTED AREA
# ============================================================

class AreaAllocation(BaseModel):
    """Complete allocation result for one affected geographical area."""
    area_id: int = Field(
        ...,
        ge=1,
        description="Area ID from ai_routing_areas",
    )
    area_name: str = Field(
        ...,
        min_length=1,
        description="Area name from ai_routing_areas",
    )
    intersection_percentage: float = Field(
        ...,
        ge=0,
        le=100,
        description="% of the area covered by the disaster polygon (from Phase E)",
    )
    estimated_affected_population: int = Field(
        ...,
        ge=0,
        description="Estimated population affected in this area (from Phase E)",
    )
    estimated_affected_houses: int = Field(
        ...,
        ge=0,
        description="Estimated houses affected in this area (from Phase E)",
    )
    resources: list[ResourceAllocationRow] = Field(
        ...,
        min_length=1,
        description="Five resource rows: general_beds, icu_beds, ambulances, medical_staff, shelter_spots",
    )


# ============================================================
# OUTPUT — TOP-LEVEL RESPONSE
# ============================================================

class AllocationResponse(BaseModel):
    """
    Full Phase H response.

    One AreaAllocation per affected area.
    Only areas with intersection_percentage > 0 are included.
    """
    disaster_id: int = Field(
        ...,
        ge=1,
    )
    incident_name: str = Field(
        ...,
        min_length=1,
    )
    disaster_type: str = Field(
        ...,
        description="LANDSLIDE or EARTHQUAKE",
    )

    total_areas_affected: int = Field(
        ...,
        ge=0,
        description="Number of areas that intersect the disaster",
    )
    total_areas_checked: int = Field(
        ...,
        ge=0,
        description="Total saved areas that were considered",
    )

    areas: list[AreaAllocation] = Field(
        default_factory=list,
        description="One entry per affected area (empty if no areas intersect)",
    )

    methodology_note: str = Field(
        ...,
        min_length=1,
        description="Human-readable explanation of how requirements were computed",
    )
    assumptions_note: str = Field(
        ...,
        min_length=1,
        description="Human-readable explanation of the underlying assumptions",
    )
    limitation_notes: list[str] = Field(
        default_factory=list,
        description=(
            "Data limitations encountered during allocation. "
            "Examples: 'N hospitals had NULL available_beds — treated as 0', "
            "'M facilities had no coordinates and were excluded from distance calculation', "
            "'Ambulance count = hospitals where ambulance_available=true (1 per hospital)'."
        ),
    )