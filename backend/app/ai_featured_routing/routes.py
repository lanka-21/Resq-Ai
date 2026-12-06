"""
FastAPI routes for AI-Featured Routing — Phase C.
Only geographical areas (ai_routing_areas) are handled here.
No disaster, no assessment, no routing in this phase.
"""

from fastapi import APIRouter, HTTPException

from backend.app.ai_featured_routing.schemas import AreaCreate, AreaResponse
from backend.app.ai_featured_routing.service import (
    create_area,
    list_areas,
    get_area,
    remove_area,
)


router = APIRouter(
    prefix="/api/v1/ai-routing",
    tags=["AI-Featured Routing — Areas"],
)


# ============================================================
# CREATE — POST /api/v1/ai-routing/areas
# ============================================================
@router.post("/areas", response_model=AreaResponse, status_code=201)
def create_new_area(payload: AreaCreate):
    """
    Save a new geographical area with its polygon, population data and metadata.
    The polygon must be a valid GeoJSON Polygon or MultiPolygon.
    """
    try:
        saved = create_area(payload)
        return saved
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save area: {str(e)}",
        )


# ============================================================
# READ ALL — GET /api/v1/ai-routing/areas
# ============================================================
@router.get("/areas", response_model=list[AreaResponse])
def get_areas():
    """
    Return all saved geographical areas, newest first.
    Used to restore the map on page reload.
    """
    try:
        return list_areas()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load areas: {str(e)}",
        )


# ============================================================
# READ ONE — GET /api/v1/ai-routing/areas/{area_id}
# ============================================================
@router.get("/areas/{area_id}", response_model=AreaResponse)
def get_single_area(area_id: int):
    """Return a single area by id."""
    record = get_area(area_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Area with id={area_id} not found.",
        )
    return record


# ============================================================
# DELETE — DELETE /api/v1/ai-routing/areas/{area_id}
# ============================================================
@router.delete("/areas/{area_id}", status_code=200)
def delete_single_area(area_id: int):
    """Delete a single area by id."""
    deleted = remove_area(area_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Area with id={area_id} not found.",
        )
    return {"message": f"Area with id={area_id} deleted successfully."}

# ============================================================
# DISASTER INCIDENTS
# ============================================================

from backend.app.ai_featured_routing.schemas import (
    DisasterCreate,
    DisasterResponse,
    BlockedRoadCreate,
    BlockedRoadResponse,
)
from backend.app.ai_featured_routing.service import (
    create_disaster,
    list_disasters,
    get_disaster,
    remove_disaster,
    create_blocked_road,
    list_blocked_roads,
    remove_blocked_road,
)


@router.post("/disasters", response_model=DisasterResponse, status_code=201)
def create_new_disaster(payload: DisasterCreate):
    """
    Save a new disaster (landslide or earthquake) with its polygon and metadata.
    """
    try:
        return create_disaster(payload)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save disaster: {str(e)}",
        )


@router.get("/disasters", response_model=list[DisasterResponse])
def get_disasters():
    """Return all saved disasters, newest first."""
    try:
        return list_disasters()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load disasters: {str(e)}",
        )


@router.get("/disasters/{disaster_id}", response_model=DisasterResponse)
def get_single_disaster(disaster_id: int):
    """Return a single disaster by id."""
    record = get_disaster(disaster_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster with id={disaster_id} not found.",
        )
    return record


@router.delete("/disasters/{disaster_id}", status_code=200)
def delete_single_disaster(disaster_id: int):
    """
    Delete a disaster by id.
    Cascades to blocked roads referencing it.
    """
    deleted = remove_disaster(disaster_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster with id={disaster_id} not found.",
        )
    return {"message": f"Disaster with id={disaster_id} deleted successfully."}


# ============================================================
# BLOCKED ROADS / OBSTACLE REGIONS
# ============================================================

@router.post("/blocked-roads", response_model=BlockedRoadResponse, status_code=201)
def create_new_blocked_road(payload: BlockedRoadCreate):
    """Save a new blocked road / obstacle region polygon."""
    try:
        return create_blocked_road(payload)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save blocked road: {str(e)}",
        )


@router.get("/blocked-roads", response_model=list[BlockedRoadResponse])
def get_blocked_roads():
    """Return all saved blocked roads, newest first."""
    try:
        return list_blocked_roads()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load blocked roads: {str(e)}",
        )


@router.delete("/blocked-roads/{blocked_road_id}", status_code=200)
def delete_single_blocked_road(blocked_road_id: int):
    """Delete a blocked road by id."""
    deleted = remove_blocked_road(blocked_road_id)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Blocked road with id={blocked_road_id} not found.",
        )
    return {"message": f"Blocked road with id={blocked_road_id} deleted successfully."}



# ============================================================
# IMPACT ASSESSMENT (Phase E)
# ============================================================

from backend.app.ai_featured_routing.schemas import (
    ImpactAssessmentRequest,
    ImpactAssessmentResponse,
)
from backend.app.ai_featured_routing.impact_service import assess_disaster_impact


@router.post(
    "/impact-assessment",
    response_model=ImpactAssessmentResponse,
    status_code=200,
)
def assess_impact(payload: ImpactAssessmentRequest):
    """
    Run AI impact assessment for a specific disaster.
    
    Returns, for every saved geographical area:
      - Area name and total houses/population
      - Overlap area and overlap percentage
      - Estimated affected houses and population (rounded)
    
    All area/intersection calculations are performed in EPSG:32643 (UTM Zone 43N).
    Estimates are based on uniform distribution and are clearly labeled as such.
    """
    try:
        return assess_disaster_impact(payload.disaster_id)
    except ValueError as e:
        # Raised when the disaster is not found or has an invalid polygon
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to assess impact: {str(e)}",
        )





    # ============================================================
# RESOURCE ESTIMATION (Phase F)
# ============================================================

from backend.app.ai_featured_routing.schemas import (
    ResourceEstimateRequest,
    ResourceEstimateResponse,
)
from backend.app.ai_featured_routing.resource_service import estimate_resources


@router.post(
    "/resource-estimate",
    response_model=ResourceEstimateResponse,
    status_code=200,
)
def get_resource_estimate(payload: ResourceEstimateRequest):
    """
    Estimate resource requirements for a specific disaster.
    
    Runs the Phase E impact assessment first, then applies configurable
    resource formulas (medical attention %, ICU %, ambulance ratio,
    staff per bed, shelter %).
    
    Returns:
      - Affected population / houses (inputs)
      - General beds, ICU beds, ambulances, medical staff, shelter capacity (outputs)
      - Assumptions used (so the calculation is verifiable)
      - Methodology and disclaimer
    
    No hospitals or shelters are assigned in this phase.
    """
    try:
        return estimate_resources(payload.disaster_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to estimate resources: {str(e)}",
        )


from backend.app.ai_featured_routing.resource_schemas import HospitalDirectCreate, ShelterDirectCreate
from backend.app.ai_featured_routing.approved_resource_service import create_approved_hospital, create_approved_shelter

@router.post("/resources/hospitals", status_code=201)
def register_approved_hospital(payload: HospitalDirectCreate):
    saved = create_approved_hospital(payload)
    return {
        "message": "Hospital saved as APPROVED.",
        "hospital_id": saved["id"],
        "hospital_name": saved["hospital_name"],
        "approval_status": saved["approval_status"],
    }

@router.post("/resources/shelters", status_code=201)
def register_approved_shelter(payload: ShelterDirectCreate):
    saved = create_approved_shelter(payload)
    return {
        "message": "Shelter saved as APPROVED.",
        "shelter_id": saved["id"],
        "shelter_name": saved["shelter_name"],
        "approval_status": saved["approval_status"],
    }



# ============================================================
# DIRECT-APPROVED RESOURCE REGISTRATION
# Saves directly with approval_status='APPROVED'. No PENDING.
# ============================================================


# ============================================================
# PHASE H — ALLOCATION (imports)
# ============================================================

from backend.app.ai_featured_routing.allocation_schemas import (
    AllocationRequest,
    AllocationResponse,
)
from backend.app.ai_featured_routing.allocation_service import allocate_resources


@router.post("/resources/hospitals", status_code=201)
def register_approved_hospital(payload: HospitalDirectCreate):
    saved = create_approved_hospital(payload)
    return {
        "message": "Hospital saved as APPROVED.",
        "hospital_id": saved["id"],
        "hospital_name": saved["hospital_name"],
        "approval_status": saved["approval_status"],
        "latitude": saved["latitude"],
        "longitude": saved["longitude"],
    }


@router.post("/resources/shelters", status_code=201)
def register_approved_shelter(payload: ShelterDirectCreate):
    saved = create_approved_shelter(payload)
    return {
        "message": "Shelter saved as APPROVED.",
        "shelter_id": saved["id"],
        "shelter_name": saved["shelter_name"],
        "approval_status": saved["approval_status"],
        "latitude": saved["latitude"],
        "longitude": saved["longitude"],
    }





# ============================================================
# PHASE H — RESOURCE ALLOCATION ENDPOINT
# ============================================================

@router.post("/allocation", response_model=AllocationResponse, status_code=200)
def allocate_for_disaster(payload: AllocationRequest):
    """
    Allocate resources per affected area for a specific disaster.

    - Computes per-area requirements from Phase E impact data using Phase F formulas
    - Allocates from real approved hospitals and shelters, nearest-first
    - Facility capacity is shared globally — no double allocation
    - Honest shortage reporting
    - No database writes — recommendations only
    """
    try:
        return allocate_resources(payload.disaster_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to allocate resources: {str(e)}",
        )


# ============================================================
# FINAL PHASE — ADVANCED GIS ROAD-NETWORK ROUTING
# ============================================================

from backend.app.ai_featured_routing.gis_schemas import (
    GisRouteRequest,
    GisRouteResponse,
)
from backend.app.ai_featured_routing.gis_routing_service import (
    compute_gis_routes_for_disaster,
)


@router.post("/gis-route", response_model=GisRouteResponse, status_code=200)
def compute_disaster_gis_routes(payload: GisRouteRequest):
    """
    Compute street-level GIS road-network routes for a disaster's Phase H allocations.

    - Consumes Phase E impact and Phase H hospital/shelter assignments
    - Uses local OSMnx drivable road network for saved areas + configurable buffer
    - Respects saved blocked-road polygons
    - Reports out-of-coverage and unreachable facilities honestly
    """
    try:
        return compute_gis_routes_for_disaster(
            disaster_id=payload.disaster_id,
            buffer_meters=payload.buffer_meters,
            include_alternative_paths=payload.include_alternative_paths,
            force_refresh_network=payload.force_refresh_network,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to compute GIS routes: {str(e)}",
        )