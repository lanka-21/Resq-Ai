"""
Isolated impact assessment service — Phase E.
Uses shapely for polygon math and pyproj for UTM projection.
No existing file imports this. No existing file is modified.

CRITICAL: All area/intersection calculations happen in EPSG:32643
(UTM Zone 43N) — a proper metric CRS — NOT in raw degrees.
"""

from shapely.geometry import shape, Polygon, MultiPolygon
from shapely.ops import transform
from pyproj import Transformer

from backend.app.ai_featured_routing.repository import (
    get_all_areas,
    get_disaster_by_id,
)
from backend.app.ai_featured_routing.schemas import (
    AreaImpactResult,
    ImpactAssessmentResponse,
)


# ============================================================
# CRS transformers — created once, reused per call
# ============================================================
# EPSG:4326 is WGS84 lat/lon (the format of our GeoJSON)
# EPSG:32643 is UTM Zone 43N (metres) — accurate for Karnataka
_TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
_FROM_UTM = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)


# ============================================================
# Geometry helpers
# ============================================================
def _geojson_to_shapely(geojson: dict):
    """
    Convert a GeoJSON geometry dict to a shapely geometry.
    Accepts Polygon or MultiPolygon.
    Returns None if invalid.
    """
    try:
        if not isinstance(geojson, dict):
            return None
        if geojson.get("type") not in ("Polygon", "MultiPolygon"):
            return None
        geom = shape(geojson)
        if geom.is_empty:
            return None
        if not geom.is_valid:
            # Try to fix self-intersection using buffer(0)
            # This is a standard shapely trick. We do NOT modify the saved geometry
            # in the database — only the in-memory copy for math.
            geom = geom.buffer(0)
            if geom.is_empty:
                return None
        return geom
    except Exception:
        return None


def _project_to_utm(geom):
    """Project a shapely geometry from WGS84 to UTM 43N (metres)."""
    return transform(_TO_UTM.transform, geom)


# ============================================================
# Main impact assessment function
# ============================================================
def assess_disaster_impact(disaster_id: int) -> dict:
    """
    Run impact assessment for one disaster.

    Steps:
      1. Load disaster polygon.
      2. Load all saved areas.
      3. For each area:
         a. Project both to UTM 43N.
         b. Compute intersection geometry.
         c. Compute intersection area / total area × 100.
         d. Compute estimated affected houses and population.
      4. Return full response.

    Raises ValueError if the disaster is not found.
    """
    # ----- 1. Load disaster -----
    disaster = get_disaster_by_id(disaster_id)
    if disaster is None:
        raise ValueError(f"Disaster with id={disaster_id} not found")

    disaster_geom_wgs = _geojson_to_shapely(disaster["polygon_geojson"])
    if disaster_geom_wgs is None:
        raise ValueError("Disaster polygon is invalid or empty")

    disaster_geom_utm = _project_to_utm(disaster_geom_wgs)

    # ----- 2. Load all areas -----
    all_areas = get_all_areas()

    results: list[AreaImpactResult] = []
    intersecting_count = 0
    total_affected_houses = 0
    total_affected_population = 0

    # ----- 3. Per-area math -----
    for area in all_areas:
        area_geom_wgs = _geojson_to_shapely(area["polygon_geojson"])

        # Handle invalid area geometry safely — never crash, just report zero
        if area_geom_wgs is None:
            results.append(AreaImpactResult(
                area_id=area["id"],
                area_name=area["area_name"],
                total_houses=area["total_houses"],
                total_population=area["total_population"],
                area_sqm=0.0,
                intersection_sqm=0.0,
                intersection_percentage=0.0,
                estimated_affected_houses=0,
                estimated_affected_population=0,
                is_estimate=True,
                notes="Area geometry is invalid or empty. Cannot assess.",
            ))
            continue

        area_geom_utm = _project_to_utm(area_geom_wgs)

        # Compute area in square metres
        area_sqm = float(area_geom_utm.area)

        if area_sqm <= 0:
            results.append(AreaImpactResult(
                area_id=area["id"],
                area_name=area["area_name"],
                total_houses=area["total_houses"],
                total_population=area["total_population"],
                area_sqm=0.0,
                intersection_sqm=0.0,
                intersection_percentage=0.0,
                estimated_affected_houses=0,
                estimated_affected_population=0,
                is_estimate=True,
                notes="Area has zero measurable size. Cannot assess.",
            ))
            continue

        # Compute intersection
        try:
            intersection_geom = area_geom_utm.intersection(disaster_geom_utm)
            intersection_sqm = float(intersection_geom.area) if not intersection_geom.is_empty else 0.0
        except Exception:
            intersection_sqm = 0.0

        # Clamp to [0, area_sqm] — numeric safety
        if intersection_sqm < 0:
            intersection_sqm = 0.0
        if intersection_sqm > area_sqm:
            intersection_sqm = area_sqm

        # Percentage of the area covered by the disaster
        pct = (intersection_sqm / area_sqm) * 100.0
        pct = round(pct, 2)

        # Estimates (only if intersection > 0)
        if intersection_sqm > 0:
            est_houses = round(area["total_houses"] * (pct / 100.0))
            est_population = round(area["total_population"] * (pct / 100.0))
            intersecting_count += 1
            notes = (
                f"Estimate assumes uniform distribution across the area. "
                f"{pct}% of the area falls inside the disaster boundary."
            )
        else:
            est_houses = 0
            est_population = 0
            notes = "Area does not intersect the disaster boundary."

        total_affected_houses += est_houses
        total_affected_population += est_population

        results.append(AreaImpactResult(
            area_id=area["id"],
            area_name=area["area_name"],
            total_houses=area["total_houses"],
            total_population=area["total_population"],
            area_sqm=round(area_sqm, 2),
            intersection_sqm=round(intersection_sqm, 2),
            intersection_percentage=pct,
            estimated_affected_houses=est_houses,
            estimated_affected_population=est_population,
            is_estimate=True,
            notes=notes,
        ))

    # ----- 4. Build response -----
    response = ImpactAssessmentResponse(
        disaster_id=disaster["id"],
        incident_name=disaster["incident_name"],
        disaster_type=disaster["disaster_type"],
        total_areas_checked=len(all_areas),
        intersecting_areas_count=intersecting_count,
        total_estimated_affected_houses=total_affected_houses,
        total_estimated_affected_population=total_affected_population,
        results=results,
        methodology_note=(
            "Intersection percentage = (intersection area / total area) × 100. "
            "Estimated affected = total count × intersection percentage / 100. "
            "Areas computed in EPSG:32643 (UTM Zone 43N)."
        ),
        assumptions_note=(
            "These are ESTIMATES, not confirmed casualty or damage figures. "
            "The calculation assumes houses and people are uniformly distributed "
            "across each area polygon. Actual affected counts may differ."
        ),
    )

    return response.model_dump()