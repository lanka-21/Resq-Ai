"""
Phase H — Intelligent Resource Allocation Service.

Matches Phase E per-area impact data + Phase F formulas against real
approved hospitals and shelters in the database.

Key design:
  - Requirements are computed PER AREA using Phase F's ASSUMPTIONS (imported, not duplicated)
  - Facility capacity is tracked GLOBALLY — no double allocation
  - Facilities allocated nearest-first within each area
  - Areas sorted by affected population descending (most people served first)
  - Only APPROVED facilities
  - NULL availability treated as 0
  - Ambulances: 1 per hospital where ambulance_available=true (never sum ambulance_count)
  - Shortage = max(0, required - allocated)
  - No database writes — this is a pure recommendation function
"""

import math
from shapely.geometry import shape, Point
from pyproj import Transformer
from backend.app.ai_featured_routing.repository import get_area_by_id
from backend.app.ai_featured_routing.impact_service import assess_disaster_impact
from backend.app.ai_featured_routing.resource_service import ASSUMPTIONS
from backend.app.ai_featured_routing.allocation_schemas import (
    AllocationResponse,
    AreaAllocation,
    ResourceAllocationRow,
    FacilityAllocation,
)
from database.hospital.hospital_repository import get_hospitals_by_status
from database.shelter.shelter_repository import get_shelters_by_status

# ============================================================
# UTM 43N transformer — same projection as Phase E
# ============================================================
_TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)


# ============================================================
# Helpers
# ============================================================

def _safe_int(value) -> int:
    """Treat NULL / None / negative as 0."""
    if value is None:
        return 0
    try:
        v = int(value)
        return v if v > 0 else 0
    except (TypeError, ValueError):
        return 0


def _safe_float(value):
    """Return float or None (for coordinates)."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _has_valid_coords(lat, lon) -> bool:
    lat_f = _safe_float(lat)
    lon_f = _safe_float(lon)
    if lat_f is None or lon_f is None:
        return False
    if not (-90 <= lat_f <= 90):
        return False
    if not (-180 <= lon_f <= 180):
        return False
    return True


def _area_centroid_wgs84(polygon_geojson: dict):
    """
    Get the centroid (lat, lon) of a polygon.
    Returns None if the polygon is invalid or empty.
    """
    try:
        geom = shape(polygon_geojson)
        if geom.is_empty:
            return None
        if not geom.is_valid:
            geom = geom.buffer(0)
            if geom.is_empty:
                return None
        c = geom.centroid
        return (float(c.y), float(c.x))  # (lat, lon)
    except Exception:
        return None


def _utm_point(lat: float, lon: float) -> Point:
    """Project a WGS84 (lat, lon) to UTM 43N (x, y) metres."""
    x, y = _TO_UTM.transform(lon, lat)  # Transformer expects (lon, lat)
    return Point(x, y)


# ============================================================
# Per-area resource requirement calculation (uses Phase F ASSUMPTIONS)
# ============================================================

def _compute_area_requirements(affected_people: int) -> dict:
    """
    Apply the exact Phase F formulas to a single area's affected population.
    Returns a dict with the 5 resource requirements.
    """
    medical_cases = affected_people * (ASSUMPTIONS["medical_attention_pct"] / 100.0)
    general_beds = math.ceil(medical_cases)
    icu_beds = math.ceil(medical_cases * (ASSUMPTIONS["icu_pct_of_medical_cases"] / 100.0))
    ambulances = math.ceil(affected_people * ASSUMPTIONS["ambulance_per_affected"])
    medical_staff = math.ceil(general_beds * ASSUMPTIONS["medical_staff_per_bed"])
    shelter_spots = math.ceil(affected_people * (ASSUMPTIONS["shelter_pct_of_affected"] / 100.0))

    return {
        "general_beds": general_beds,
        "icu_beds": icu_beds,
        "ambulances": ambulances,
        "medical_staff": medical_staff,
        "shelter_spots": shelter_spots,
    }


# ============================================================
# Facility allocation from a shared pool
# ============================================================

def _allocate_resource_for_area(
    required: int,
    candidates: list[dict],
    resource_type: str,
    pool_key: str,
    shared_pool: dict,
    facility_type: str,
    limitation_collector: dict,
) -> ResourceAllocationRow:
    """
    Allocate a single resource for a single area.

    resource_type: the label to show (e.g., "general_beds") — must be one of the 5 literals
    pool_key: the shared_pool key to deduct from (e.g., "available_beds")
    """
    # Total available across all facilities at this moment
    total_available = sum(shared_pool.values())

    remaining_needed = required
    allocations = []

    for facility in candidates:
        if remaining_needed <= 0:
            break

        fid = facility["id"]
        current_capacity = shared_pool.get(fid, 0)
        if current_capacity <= 0:
            continue

        take = min(current_capacity, remaining_needed)
        before = current_capacity
        after = current_capacity - take
        shared_pool[fid] = after
        remaining_needed -= take

        allocations.append(FacilityAllocation(
            facility_id=fid,
            facility_name=facility["name"],
            facility_type=facility_type,
            distance_km=round(facility["distance_km"], 3),
            allocated_quantity=take,
            facility_capacity_before=before,
            facility_capacity_after=after,
        ))

    allocated_total = sum(a.allocated_quantity for a in allocations)
    shortage = max(0, required - allocated_total)

    return ResourceAllocationRow(
        resource_type=resource_type,
        required=required,
        available=total_available,
        allocated=allocated_total,
        shortage=shortage,
        allocations=allocations,
    )

# ============================================================
# Main entry point
# ============================================================

def allocate_resources(disaster_id: int) -> dict:
    """
    Run Phase H allocation for a disaster.

    Steps:
      1. Run Phase E impact → get per-area affected populations
      2. Load approved hospitals and shelters from MySQL
      3. Precompute distances (area centroid → facility) once
      4. Sort affected areas by affected population descending
      5. For each area, allocate each resource nearest-first from the shared pool
      6. Return the full response

    Raises:
        ValueError: if the disaster is not found (propagated from Phase E)
    """
    limitation_notes = []

    # ----- 1. Phase E impact -----
    impact = assess_disaster_impact(disaster_id)

    # ----- 2. Load approved facilities -----
    hospitals = get_hospitals_by_status("APPROVED")
    shelters = get_shelters_by_status("APPROVED")

    # Filter to only facilities with valid coordinates
    valid_hospitals = []
    hospitals_no_coords = 0
    for h in hospitals:
        if _has_valid_coords(h.get("latitude"), h.get("longitude")):
            valid_hospitals.append(h)
        else:
            hospitals_no_coords += 1
    if hospitals_no_coords > 0:
        limitation_notes.append(
            f"{hospitals_no_coords} hospital(s) had no valid coordinates and were excluded "
            f"from distance-based allocation."
        )

    valid_shelters = []
    shelters_no_coords = 0
    for s in shelters:
        if _has_valid_coords(s.get("latitude"), s.get("longitude")):
            valid_shelters.append(s)
        else:
            shelters_no_coords += 1
    if shelters_no_coords > 0:
        limitation_notes.append(
            f"{shelters_no_coords} shelter(s) had no valid coordinates and were excluded "
            f"from distance-based allocation."
        )

    # ----- 3. Build shared capacity pools -----
    # Hospitals
    shared_beds = {}
    shared_icu = {}
    shared_staff = {}
    shared_ambulances = {}

    null_beds_count = 0
    null_icu_count = 0
    null_staff_count = 0

    for h in valid_hospitals:
        hid = h["id"]
        beds_val = h.get("available_beds")
        if beds_val is None:
            null_beds_count += 1
            shared_beds[hid] = 0
        else:
            shared_beds[hid] = _safe_int(beds_val)

        icu_val = h.get("available_icu_beds")
        if icu_val is None:
            null_icu_count += 1
            shared_icu[hid] = 0
        else:
            shared_icu[hid] = _safe_int(icu_val)

        staff_val = h.get("medical_staff")
        if staff_val is None:
            null_staff_count += 1
            shared_staff[hid] = 0
        else:
            shared_staff[hid] = _safe_int(staff_val)

        # Ambulances: 1 per hospital where ambulance_available=true
        shared_ambulances[hid] = 1 if h.get("ambulance_available") else 0

    if null_beds_count > 0:
        limitation_notes.append(
            f"{null_beds_count} hospital(s) had NULL available_beds — treated as 0."
        )
    if null_icu_count > 0:
        limitation_notes.append(
            f"{null_icu_count} hospital(s) had NULL available_icu_beds — treated as 0."
        )
    if null_staff_count > 0:
        limitation_notes.append(
            f"{null_staff_count} hospital(s) had NULL medical_staff — treated as 0."
        )

    limitation_notes.append(
        f"Ambulances counted as 1 per hospital where ambulance_available=true "
        f"(never summed from ambulance_count)."
    )

    # Shelters
    shared_shelter_capacity = {}
    null_capacity_count = 0
    for s in valid_shelters:
        sid = s["id"]
        cap_val = s.get("available_capacity")
        if cap_val is None:
            null_capacity_count += 1
            shared_shelter_capacity[sid] = 0
        else:
            shared_shelter_capacity[sid] = _safe_int(cap_val)
    if null_capacity_count > 0:
        limitation_notes.append(
            f"{null_capacity_count} shelter(s) had NULL available_capacity — treated as 0."
        )

    # ----- 4. Filter to affected areas only, sort by affected population desc -----
    affected_results = [
        r for r in impact["results"] if r.get("intersection_percentage", 0) > 0
    ]
    affected_results.sort(
        key=lambda r: r.get("estimated_affected_population", 0),
        reverse=True,
    )

    # ----- 5. For each area, allocate -----
    area_allocations = []

    for area_result in affected_results:
        # Fetch the area's polygon to compute its centroid
        area_row = get_area_by_id(area_result["area_id"])
        if area_row is None:
            limitation_notes.append(
                f"Area {area_result['area_name']} (ID {area_result['area_id']}) "
                f"could not be loaded — skipped."
            )
            continue

        area_centroid = _area_centroid_wgs84(area_row["polygon_geojson"])
        if area_centroid is None:
            limitation_notes.append(
                f"Area {area_result['area_name']} (ID {area_result['area_id']}) "
                f"had no valid centroid — skipped."
            )
            continue

        area_utm = _utm_point(area_centroid[0], area_centroid[1])

        # Precompute distances to all hospitals
        hospital_candidates = []
        for h in valid_hospitals:
            try:
                h_lat = float(h["latitude"])
                h_lon = float(h["longitude"])
                h_utm = _utm_point(h_lat, h_lon)
                dist_km = area_utm.distance(h_utm) / 1000.0
                hospital_candidates.append({
                    "id": h["id"],
                    "name": h["hospital_name"],
                    "distance_km": dist_km,
                })
            except Exception:
                continue
        hospital_candidates.sort(key=lambda x: x["distance_km"])

        # Precompute distances to all shelters
        shelter_candidates = []
        for s in valid_shelters:
            try:
                s_lat = float(s["latitude"])
                s_lon = float(s["longitude"])
                s_utm = _utm_point(s_lat, s_lon)
                dist_km = area_utm.distance(s_utm) / 1000.0
                shelter_candidates.append({
                    "id": s["id"],
                    "name": s["shelter_name"],
                    "distance_km": dist_km,
                })
            except Exception:
                continue
        shelter_candidates.sort(key=lambda x: x["distance_km"])

        # Compute per-area requirements
        required = _compute_area_requirements(
            area_result["estimated_affected_population"]
        )

        # Allocate each resource from the shared pool
        resources = [
            _allocate_resource_for_area(
                 required=required["general_beds"],
                candidates=hospital_candidates,
                resource_type="general_beds",      
                pool_key="available_beds",        
                shared_pool=shared_beds,
                facility_type="hospital",
                limitation_collector=None,
            ),
            _allocate_resource_for_area(
                required=required["icu_beds"],
                candidates=hospital_candidates,
                resource_type="icu_beds",
                pool_key="available_icu_beds",
                shared_pool=shared_icu,
                facility_type="hospital",
                limitation_collector=None,
            ),
            _allocate_resource_for_area(
                required=required["ambulances"],
                candidates=hospital_candidates,
                resource_type="ambulances",
                pool_key="ambulance_available",
                shared_pool=shared_ambulances,
                facility_type="hospital",
                limitation_collector=None,
            ),
            _allocate_resource_for_area(
                required=required["medical_staff"],
                candidates=hospital_candidates,
                resource_type="medical_staff",
                pool_key="medical_staff",
                shared_pool=shared_staff,
                facility_type="hospital",
                limitation_collector=None,
            ),
            _allocate_resource_for_area(
                required=required["shelter_spots"],
                candidates=shelter_candidates,
                resource_type="shelter_spots",
                pool_key="available_capacity",
                shared_pool=shared_shelter_capacity,
                facility_type="shelter",
                limitation_collector=None,
            ),
        ]

        area_allocations.append(AreaAllocation(
            area_id=area_result["area_id"],
            area_name=area_result["area_name"],
            intersection_percentage=area_result["intersection_percentage"],
            estimated_affected_population=area_result["estimated_affected_population"],
            estimated_affected_houses=area_result["estimated_affected_houses"],
            resources=resources,
        ))

    # ----- 6. Build response -----
    response = AllocationResponse(
        disaster_id=impact["disaster_id"],
        incident_name=impact["incident_name"],
        disaster_type=impact["disaster_type"],
        total_areas_affected=len(affected_results),
        total_areas_checked=impact["total_areas_checked"],
        areas=area_allocations,
        methodology_note=(
            "Per-area requirements are computed from each area's estimated affected "
            "population using the SAME Phase F formulas (imported from resource_service.py). "
            "Areas are processed in descending order of affected population, so the largest "
            "affected population is served first. Facilities are allocated nearest-first by "
            "UTM 43N distance. Facility capacity is shared globally across all affected areas "
            "— no capacity is double-allocated. Shortage = max(0, required - allocated)."
        ),
        assumptions_note=(
            "Only APPROVED hospitals and shelters are considered. NULL availability is "
            "treated as 0. Ambulances = 1 per hospital where ambulance_available=true "
            "(never summed from ambulance_count). Allocations are recommendations only — "
            "nothing is reserved or written to the database."
        ),
        limitation_notes=limitation_notes,
    )

    return response.model_dump()