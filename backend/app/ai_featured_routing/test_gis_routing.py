"""
End-to-end verification tests for AI-Featured Routing Final Phase (OSMnx GIS Routing).

Tests real OSMnx OpenStreetMap road-network download, local GraphML caching,
Phase E + Phase F + Phase H integration, consolidated multi-resource facility routing,
out-of-coverage exclusion, blocked-road exclusion, unreachability handling,
and FastAPI endpoint /api/v1/ai-routing/gis-route.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from backend.app.main import app
from backend.app.ai_featured_routing.gis_routing_service import compute_gis_routes_for_disaster


# Realistic Shivamogga polygons around SHIVAMOGGA_CENTER (13.93157, 75.56791)
SAMPLE_AREAS = [
    {
        "id": 1,
        "area_name": "AREA-1",
        "total_houses": 400,
        "total_population": 1800,
        "polygon_geojson": {
            "type": "Polygon",
            "coordinates": [[
                [75.5600, 13.9280],
                [75.5680, 13.9280],
                [75.5680, 13.9350],
                [75.5600, 13.9350],
                [75.5600, 13.9280],
            ]],
        },
    },
    {
        "id": 2,
        "area_name": "AREA-2",
        "total_houses": 300,
        "total_population": 1400,
        "polygon_geojson": {
            "type": "Polygon",
            "coordinates": [[
                [75.5690, 13.9280],
                [75.5760, 13.9280],
                [75.5760, 13.9350],
                [75.5690, 13.9350],
                [75.5690, 13.9280],
            ]],
        },
    },
]

SAMPLE_DISASTER = {
    "id": 101,
    "incident_name": "Shivamogga Central Landslide Test",
    "disaster_type": "LANDSLIDE",
    "severity": "HIGH",
    "magnitude": None,
    "status": "ACTIVE",
    "polygon_geojson": {
        "type": "Polygon",
        "coordinates": [[
            [75.5620, 13.9295],
            [75.5670, 13.9295],
            [75.5670, 13.9335],
            [75.5620, 13.9335],
            [75.5620, 13.9295],
        ]],
    },
}

# Includes:
# - Local hospital 10 & 11 (same coordinates to verify distinct facility_id preservation)
# - Distant hospital 99 (~150 km away in Bengaluru direction -> must be excluded_out_of_coverage)
SAMPLE_HOSPITALS = [
    {
        "id": 10,
        "hospital_name": "McGann Teaching Hospital",
        "latitude": 13.9339,
        "longitude": 75.5668,
        "available_beds": 10,
        "available_icu_beds": 2,
        "medical_staff": 20,
        "ambulance_available": True,
    },
    {
        "id": 11,
        "hospital_name": "Shivamogga Trauma Wing",
        "latitude": 13.9339,
        "longitude": 75.5668,
        "available_beds": 50,
        "available_icu_beds": 15,
        "medical_staff": 80,
        "ambulance_available": True,
    },
    {
        "id": 99,
        "hospital_name": "Distant Test Hospital",
        "latitude": 13.0000,
        "longitude": 77.5000,
        "available_beds": 200,
        "available_icu_beds": 50,
        "medical_staff": 300,
        "ambulance_available": True,
    },
]

SAMPLE_SHELTERS = [
    {
        "id": 20,
        "shelter_name": "District Stadium Relief Camp",
        "latitude": 13.9302,
        "longitude": 75.5735,
        "available_capacity": 500,
    },
]

SAMPLE_BLOCKED_ROADS = [
    {
        "id": 1,
        "disaster_id": 101,
        "reason": "Landslide debris across arterial road",
        "polygon_geojson": {
            "type": "Polygon",
            "coordinates": [[
                [75.5660, 13.9310],
                [75.5672, 13.9310],
                [75.5672, 13.9320],
                [75.5660, 13.9320],
                [75.5660, 13.9310],
            ]],
        },
    }
]


def _patch_all_repos():
    """Patch DB repository calls across impact_service, allocation_service, and gis_routing_service."""
    return [
        patch("backend.app.ai_featured_routing.impact_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.impact_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch(
            "backend.app.ai_featured_routing.allocation_service.get_area_by_id",
            side_effect=lambda aid: next((a for a in SAMPLE_AREAS if a["id"] == aid), None),
        ),
        patch("backend.app.ai_featured_routing.allocation_service.get_hospitals_by_status", return_value=SAMPLE_HOSPITALS),
        patch("backend.app.ai_featured_routing.allocation_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_blocked_roads", return_value=SAMPLE_BLOCKED_ROADS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_hospitals_by_status", return_value=SAMPLE_HOSPITALS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
    ]


def test_real_osmnx_gis_routing_and_caching():
    patches = _patch_all_repos()
    for p in patches:
        p.start()
    try:
        # Run 1 (builds or loads local OSMnx graph)
        res1 = compute_gis_routes_for_disaster(
            disaster_id=101,
            buffer_meters=1200.0,
            include_alternative_paths=True,
            force_refresh_network=False,
        )
        assert res1["disaster_id"] == 101
        assert res1["network"]["node_count"] > 50
        assert res1["network"]["edge_count"] > 50
        assert res1["network"]["blocked_edges_removed"] >= 0
        assert len(res1["areas"]) == 1  # Only AREA-1 intersects SAMPLE_DISASTER

        area = res1["areas"][0]
        assert area["area_name"] == "AREA-1"
        assert area["origin_point"]["node_id"] is not None

        routes_by_key = {(r["facility_type"], r["facility_id"]): r for r in area["routes"]}
        # Hospital 10 & Hospital 11 share identical coordinates -> both preserved!
        assert ("hospital", 10) in routes_by_key
        assert ("hospital", 11) in routes_by_key
        assert ("shelter", 20) in routes_by_key

        # Hospital 10 consolidated multiple resource types
        h10 = routes_by_key[("hospital", 10)]
        assert h10["status"] == "routed"
        assert h10["route_geojson"]["type"] == "LineString"
        assert len(h10["route_geojson"]["coordinates"]) >= 2
        assert h10["road_distance_km"] >= 0
        assert h10["estimated_travel_time_min"] >= 0
        assert len(h10["allocated_resources"]) >= 2

        # Shelter 20 routed
        s20 = routes_by_key[("shelter", 20)]
        assert s20["status"] == "routed"
        assert s20["route_geojson"]["type"] == "LineString"
        assert len(s20["route_geojson"]["coordinates"]) >= 2

        # Run 2 (must hit memory/disk cache!)
        res2 = compute_gis_routes_for_disaster(
            disaster_id=101,
            buffer_meters=1200.0,
            include_alternative_paths=False,
            force_refresh_network=False,
        )
        assert res2["network"]["cache_hit"] is True

        # Test FastAPI endpoint POST /api/v1/ai-routing/gis-route
        client = TestClient(app)
        api_res = client.post(
            "/api/v1/ai-routing/gis-route",
            json={"disaster_id": 101, "buffer_meters": 1200.0},
        )
        assert api_res.status_code == 200
        api_json = api_res.json()
        assert api_json["network"]["cache_hit"] is True
        assert api_json["summary"]["routed_count"] >= 2

        print("TEST 1 PASSED:", api_json["summary"])
    finally:
        for p in patches:
            p.stop()


def test_distant_facility_excluded_and_unreachability():
    # Make local hospitals have 0 capacity so Phase H assigns Distant Hospital #99
    hospitals_zero_local = [
        {**SAMPLE_HOSPITALS[0], "available_beds": 0, "available_icu_beds": 0, "medical_staff": 0, "ambulance_available": False},
        SAMPLE_HOSPITALS[2],  # Distant hospital #99
    ]
    patches = [
        patch("backend.app.ai_featured_routing.impact_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.impact_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch(
            "backend.app.ai_featured_routing.allocation_service.get_area_by_id",
            side_effect=lambda aid: next((a for a in SAMPLE_AREAS if a["id"] == aid), None),
        ),
        patch("backend.app.ai_featured_routing.allocation_service.get_hospitals_by_status", return_value=hospitals_zero_local),
        patch("backend.app.ai_featured_routing.allocation_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_blocked_roads", return_value=[]),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_hospitals_by_status", return_value=hospitals_zero_local),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
    ]
    for p in patches:
        p.start()
    try:
        res = compute_gis_routes_for_disaster(disaster_id=101, buffer_meters=1200.0)
        area = res["areas"][0]
        routes_by_key = {(r["facility_type"], r["facility_id"]): r for r in area["routes"]}
        h99 = routes_by_key[("hospital", 99)]
        assert h99["status"] == "excluded_out_of_coverage"
        assert h99["route_geojson"] is None
        assert h99["total_allocated_units"] > 0
        assert "Outside local" in h99["status_reason"]
        assert res["summary"]["excluded_out_of_coverage_count"] == 1
        print("TEST 2 PASSED: Distant facility honestly excluded ->", h99["status_reason"])
    finally:
        for p in patches:
            p.stop()


def test_blocked_road_causes_unreachable_when_surrounded():
    # Cover the shelter completely with a blocked-road polygon so every incident edge is removed
    blocking_shelter = [
        {
            "id": 999,
            "disaster_id": 101,
            "reason": "Total road collapse around shelter",
            "polygon_geojson": {
                "type": "Polygon",
                "coordinates": [[
                    [75.5715, 13.9285],
                    [75.5755, 13.9285],
                    [75.5755, 13.9320],
                    [75.5715, 13.9320],
                    [75.5715, 13.9285],
                ]],
            },
        }
    ]
    patches = [
        patch("backend.app.ai_featured_routing.impact_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.impact_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch(
            "backend.app.ai_featured_routing.allocation_service.get_area_by_id",
            side_effect=lambda aid: next((a for a in SAMPLE_AREAS if a["id"] == aid), None),
        ),
        patch("backend.app.ai_featured_routing.allocation_service.get_hospitals_by_status", return_value=SAMPLE_HOSPITALS),
        patch("backend.app.ai_featured_routing.allocation_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_blocked_roads", return_value=blocking_shelter),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_hospitals_by_status", return_value=SAMPLE_HOSPITALS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
    ]
    for p in patches:
        p.start()
    try:
        res = compute_gis_routes_for_disaster(disaster_id=101, buffer_meters=1200.0)
        assert res["network"]["blocked_edges_removed"] > 0
        area = res["areas"][0]
        routes_by_key = {(r["facility_type"], r["facility_id"]): r for r in area["routes"]}
        s20 = routes_by_key[("shelter", 20)]
        assert s20["status"] == "unreachable"
        assert s20["route_geojson"] is None
        # Hospitals outside the blocked zone must continue routing normally
        assert routes_by_key[("hospital", 10)]["status"] == "routed"
        assert routes_by_key[("hospital", 11)]["status"] == "routed"
        print("TEST 3 PASSED: Blocked shelter honestly unreachable while outside hospitals routed ->", s20["status_reason"])
    finally:
        for p in patches:
            p.stop()


def test_disaster_polygon_not_confused_with_blocked_zone():
    """
    A hospital placed INSIDE the disaster polygon (but outside any blocked-road polygon)
    must still route normally — general disaster boundary != blocked-road exclusion zone.
    """
    hospital_inside_disaster = [
        {
            "id": 15,
            "hospital_name": "Disaster Zone Field Hospital",
            "latitude": 13.9315,
            "longitude": 75.5645,
            "available_beds": 40,
            "available_icu_beds": 10,
            "medical_staff": 60,
            "ambulance_available": True,
        },
    ]
    patches = [
        patch("backend.app.ai_featured_routing.impact_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.impact_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch(
            "backend.app.ai_featured_routing.allocation_service.get_area_by_id",
            side_effect=lambda aid: next((a for a in SAMPLE_AREAS if a["id"] == aid), None),
        ),
        patch("backend.app.ai_featured_routing.allocation_service.get_hospitals_by_status", return_value=hospital_inside_disaster),
        patch("backend.app.ai_featured_routing.allocation_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_disaster_by_id", return_value=SAMPLE_DISASTER),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_areas", return_value=SAMPLE_AREAS),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_all_blocked_roads", return_value=[]),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_hospitals_by_status", return_value=hospital_inside_disaster),
        patch("backend.app.ai_featured_routing.gis_routing_service.get_shelters_by_status", return_value=SAMPLE_SHELTERS),
    ]
    for p in patches:
        p.start()
    try:
        res = compute_gis_routes_for_disaster(disaster_id=101, buffer_meters=1200.0)
        area = res["areas"][0]
        routes_by_key = {(r["facility_type"], r["facility_id"]): r for r in area["routes"]}
        h15 = routes_by_key[("hospital", 15)]
        assert h15["status"] == "routed"
        assert h15["route_geojson"]["type"] == "LineString"
        print("TEST 4 PASSED: Facility inside disaster polygon (no blocked road) routed normally.")
    finally:
        for p in patches:
            p.stop()


if __name__ == "__main__":
    test_real_osmnx_gis_routing_and_caching()
    test_distant_facility_excluded_and_unreachability()
    test_blocked_road_causes_unreachable_when_surrounded()
    test_disaster_polygon_not_confused_with_blocked_zone()
    print("\nALL GIS ROUTING TESTS PASSED SUCCESSFULLY.")
