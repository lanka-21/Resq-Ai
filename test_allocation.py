"""
Phase H dry-run test.
Run: python test_allocation.py
"""

from backend.app.ai_featured_routing.allocation_service import allocate_resources


def run_test(disaster_id: int, label: str):
    print(f"\n{'=' * 70}")
    print(f"  ALLOCATION FOR {label} (disaster {disaster_id})")
    print(f"{'=' * 70}")

    result = allocate_resources(disaster_id)

    print(f"Disaster: {result['incident_name']} ({result['disaster_type']})")
    print(f"Areas affected: {result['total_areas_affected']} / {result['total_areas_checked']} checked")
    print()

    for area in result["areas"]:
        print(f"--- AREA: {area['area_name']} (id {area['area_id']}) ---")
        print(f"  Intersection: {area['intersection_percentage']}%")
        print(f"  Affected population: {area['estimated_affected_population']}")
        print(f"  Affected houses: {area['estimated_affected_houses']}")
        print()

        for r in area["resources"]:
            status = "OK" if r["shortage"] == 0 else "SHORTAGE"
            print(
                f"  [{r['resource_type']:15}] "
                f"Required {r['required']:>4} | "
                f"Available {r['available']:>4} | "
                f"Allocated {r['allocated']:>4} | "
                f"Shortage {r['shortage']:>4}  [{status}]"
            )
            for a in r["allocations"]:
                print(
                    f"      -> {a['facility_name']} ({a['facility_type']}) "
                    f"@ {a['distance_km']} km: "
                    f"+{a['allocated_quantity']} "
                    f"(before {a['facility_capacity_before']}, "
                    f"after {a['facility_capacity_after']})"
                )
            print()

    print("=== LIMITATION NOTES ===")
    for note in result["limitation_notes"]:
        print(f"  - {note}")


if __name__ == "__main__":
    # Test 1: Overlap Test (disaster 5) - should have real allocations
    run_test(5, "OVERLAP TEST")

    # Test 2: earth-1 (disaster 2 or 4) - earthquake with smaller impact
    # Try a few IDs if 2 is wrong
    try:
        run_test(2, "EARTH-1")
    except Exception as e:
        print(f"\nCould not test disaster 2: {e}")

    # Test 3: Test Landslide (0% overlap - should show no affected areas)
    try:
        run_test(1, "TEST LANDSLIDE")
    except Exception as e:
        print(f"\nCould not test disaster 1: {e}")