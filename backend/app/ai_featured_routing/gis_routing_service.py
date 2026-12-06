"""
Orchestration service for AI-Featured Routing — Final Phase: GIS Road-Network Routing.

Connects:
  - Saved areas (AREA-1 .. AREA-4) and blocked roads from repository.py
  - Disaster polygon & Phase E/H intelligence from allocation_service.py
  - Approved hospital & shelter coordinates from hospital_repository / shelter_repository
  - Local OSMnx drivable road network from road_network_manager.py
  - Street-level A* routing engine from gis_routing_engine.py

Strict rules:
  - Phase H is the sole authority for facility assignments and quantities.
  - Only facilities inside the local buffered coverage of the saved areas are routed.
  - Distant facilities outside local coverage are honestly reported as excluded_out_of_coverage.
  - No straight-line fallback routing.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from shapely.geometry import shape

from backend.app.ai_featured_routing.allocation_service import allocate_resources
from backend.app.ai_featured_routing.gis_routing_engine import (
    RoadGraphIndex,
    apply_blocked_roads,
    compute_alternative_route,
    compute_street_route,
    select_area_origin_node,
    snap_destination_node,
)
from backend.app.ai_featured_routing.gis_schemas import (
    AllocatedResourceItem,
    AreaGisRoutingResult,
    FacilityRouteResult,
    GisRouteResponse,
    GisRoutingSummary,
    NetworkCoverageSummary,
)
from backend.app.ai_featured_routing.repository import (
    get_all_areas,
    get_all_blocked_roads,
    get_disaster_by_id,
)
from backend.app.ai_featured_routing.road_network_manager import (
    get_or_build_local_road_network,
    is_point_in_coverage,
)
from database.hospital.hospital_repository import get_hospitals_by_status
from database.shelter.shelter_repository import get_shelters_by_status


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        return f
    except (TypeError, ValueError):
        return None


def _parse_geom(geojson: dict[str, Any]):
    geom = shape(geojson)
    if not geom.is_valid:
        geom = geom.buffer(0)
    return geom


def _consolidate_area_facilities(area_alloc: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Consolidate Phase H FacilityAllocation entries per (facility_type, facility_id)
    for one affected area, retaining the complete resource breakdown.
    Separate facility_ids are never merged even if they share identical coordinates.
    """
    grouped: OrderedDict[tuple[str, int], dict[str, Any]] = OrderedDict()

    for resource_row in area_alloc.get("resources", []):
        res_type = resource_row["resource_type"]
        for alloc in resource_row.get("allocations", []):
            key = (alloc["facility_type"], int(alloc["facility_id"]))
            if key not in grouped:
                grouped[key] = {
                    "facility_id": int(alloc["facility_id"]),
                    "facility_name": alloc["facility_name"],
                    "facility_type": alloc["facility_type"],
                    "phase_h_distance_km": float(alloc["distance_km"]),
                    "allocated_resources": [],
                    "total_allocated_units": 0,
                }
            grouped[key]["allocated_resources"].append(
                AllocatedResourceItem(
                    resource_type=res_type,
                    allocated_quantity=int(alloc["allocated_quantity"]),
                    facility_capacity_before=int(alloc["facility_capacity_before"]),
                    facility_capacity_after=int(alloc["facility_capacity_after"]),
                )
            )
            grouped[key]["total_allocated_units"] += int(alloc["allocated_quantity"])

    return list(grouped.values())


def compute_gis_routes_for_disaster(
    disaster_id: int,
    buffer_meters: float = 1500.0,
    include_alternative_paths: bool = False,
    force_refresh_network: bool = False,
) -> dict[str, Any]:
    """
    Compute street-level GIS routes for all Phase H hospital and shelter
    allocations belonging to the given disaster.
    """
    # 1. Load disaster
    disaster = get_disaster_by_id(disaster_id)
    if disaster is None:
        raise ValueError(f"Disaster with id={disaster_id} not found.")

    disaster_geom_wgs = _parse_geom(disaster["polygon_geojson"])
    if disaster_geom_wgs.is_empty:
        raise ValueError(f"Disaster id={disaster_id} has an empty polygon.")

    # 2. Obtain authoritative Phase H allocation
    allocation = allocate_resources(disaster_id)
    limitation_notes: list[str] = list(allocation.get("limitation_notes", []))

    # 3. Load saved areas (AREA-1 .. AREA-4) and build/load cached local OSMnx graph
    all_areas = get_all_areas()
    areas_by_id = {int(a["id"]): a for a in all_areas}

    bundle = get_or_build_local_road_network(
        buffer_meters=buffer_meters,
        force_refresh=force_refresh_network,
        areas=all_areas,
    )

    # 4. Apply saved blocked-road polygons onto an isolated working copy of the graph
    blocked_roads_raw = get_all_blocked_roads()
    blocked_res = apply_blocked_roads(
        bundle.graph,
        blocked_roads_raw,
        disaster_id=disaster_id,
    )
    working_graph = blocked_res.working_graph
    blocked_overlays = blocked_res.overlays
    blocked_edges_removed = blocked_res.blocked_edges_removed

    # 5. Build spatial node index once and reuse across all areas and facilities
    node_index = RoadGraphIndex(working_graph)
    base_node_index = RoadGraphIndex(bundle.graph) if blocked_res.active_zones else None

    # 6. Load approved hospital & shelter coordinates
    hospitals = {int(h["id"]): h for h in get_hospitals_by_status("APPROVED")}
    shelters = {int(s["id"]): s for s in get_shelters_by_status("APPROVED")}

    # 7. Route per affected area using Phase H assignments
    area_results: list[AreaGisRoutingResult] = []
    total_assignments = 0
    total_routed = 0
    total_excluded = 0
    total_unreachable = 0
    total_road_km = 0.0
    travel_times_min: list[float] = []
    excluded_facility_names: set[str] = set()

    for area_alloc in allocation.get("areas", []):
        area_id = int(area_alloc["area_id"])
        area_row = areas_by_id.get(area_id)
        consolidated_facilities = _consolidate_area_facilities(area_alloc)

        if area_row is None:
            # Should not happen if Phase H found it, handle defensively
            origin_snap = None
            origin_ok = False
            origin_msg = f"Area id={area_id} geometry could not be loaded."
            area_geojson = None
        else:
            area_geojson = area_row["polygon_geojson"]
            area_geom_wgs = _parse_geom(area_geojson)
            origin_snap, origin_ok, origin_msg = select_area_origin_node(
                area_geom_wgs=area_geom_wgs,
                disaster_geom_wgs=disaster_geom_wgs,
                node_index=node_index,
            )

        area_routes: list[FacilityRouteResult] = []
        area_routed = 0
        area_excluded = 0
        area_unreachable = 0

        for fac in consolidated_facilities:
            total_assignments += 1
            fid = fac["facility_id"]
            ftype = fac["facility_type"]

            record = hospitals.get(fid) if ftype == "hospital" else shelters.get(fid)
            lat = _safe_float(record.get("latitude")) if record else None
            lon = _safe_float(record.get("longitude")) if record else None

            if lat is None or lon is None or not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                area_unreachable += 1
                total_unreachable += 1
                area_routes.append(
                    FacilityRouteResult(
                        facility_id=fid,
                        facility_name=fac["facility_name"],
                        facility_type=ftype,
                        latitude=lat,
                        longitude=lon,
                        phase_h_distance_km=fac["phase_h_distance_km"],
                        allocated_resources=fac["allocated_resources"],
                        total_allocated_units=fac["total_allocated_units"],
                        status="unreachable",
                        status_reason="Approved facility coordinates are missing or invalid.",
                        origin_snap=origin_snap,
                    )
                )
                continue

            # Check local coverage strictly (do NOT expand network hundreds of km)
            in_cov, dist_beyond_km = is_point_in_coverage(lat, lon, bundle.coverage_utm)
            if not in_cov:
                area_excluded += 1
                total_excluded += 1
                excluded_facility_names.add(f"{fac['facility_name']} ({ftype})")
                area_routes.append(
                    FacilityRouteResult(
                        facility_id=fid,
                        facility_name=fac["facility_name"],
                        facility_type=ftype,
                        latitude=lat,
                        longitude=lon,
                        phase_h_distance_km=fac["phase_h_distance_km"],
                        allocated_resources=fac["allocated_resources"],
                        total_allocated_units=fac["total_allocated_units"],
                        status="excluded_out_of_coverage",
                        status_reason=(
                            f"Outside local {bundle.buffer_meters / 1000.0:.2f} km buffered routing "
                            f"coverage of saved areas ({dist_beyond_km:.2f} km beyond coverage boundary). "
                            f"Phase H allocation preserved; local road route excluded."
                        ),
                        origin_snap=origin_snap,
                    )
                )
                continue

            if not origin_ok or origin_snap is None or origin_snap.node_id is None:
                area_unreachable += 1
                total_unreachable += 1
                area_routes.append(
                    FacilityRouteResult(
                        facility_id=fid,
                        facility_name=fac["facility_name"],
                        facility_type=ftype,
                        latitude=lat,
                        longitude=lon,
                        phase_h_distance_km=fac["phase_h_distance_km"],
                        allocated_resources=fac["allocated_resources"],
                        total_allocated_units=fac["total_allocated_units"],
                        status="unreachable",
                        status_reason=origin_msg,
                        origin_snap=origin_snap,
                    )
                )
                continue

            dest_snap, dest_ok, dest_msg = snap_destination_node(
                lat,
                lon,
                node_index,
                blocked_zones=blocked_res.active_zones,
                base_node_index=base_node_index,
            )
            if not dest_ok or dest_snap.node_id is None:
                area_unreachable += 1
                total_unreachable += 1
                area_routes.append(
                    FacilityRouteResult(
                        facility_id=fid,
                        facility_name=fac["facility_name"],
                        facility_type=ftype,
                        latitude=lat,
                        longitude=lon,
                        phase_h_distance_km=fac["phase_h_distance_km"],
                        allocated_resources=fac["allocated_resources"],
                        total_allocated_units=fac["total_allocated_units"],
                        status="unreachable",
                        status_reason=dest_msg,
                        origin_snap=origin_snap,
                        destination_snap=dest_snap,
                    )
                )
                continue

            computed = compute_street_route(
                graph=working_graph,
                node_index=node_index,
                origin_node=origin_snap.node_id,
                dest_node=dest_snap.node_id,
                blocked_edges_removed=blocked_edges_removed,
            )

            if not computed.reachable:
                area_unreachable += 1
                total_unreachable += 1
                area_routes.append(
                    FacilityRouteResult(
                        facility_id=fid,
                        facility_name=fac["facility_name"],
                        facility_type=ftype,
                        latitude=lat,
                        longitude=lon,
                        phase_h_distance_km=fac["phase_h_distance_km"],
                        allocated_resources=fac["allocated_resources"],
                        total_allocated_units=fac["total_allocated_units"],
                        status="unreachable",
                        status_reason=computed.reason,
                        origin_snap=origin_snap,
                        destination_snap=dest_snap,
                    )
                )
                continue

            alt_geojson = None
            alt_dist_km = None
            alt_time_min = None
            if include_alternative_paths:
                alt = compute_alternative_route(
                    graph=working_graph,
                    node_index=node_index,
                    origin_node=origin_snap.node_id,
                    dest_node=dest_snap.node_id,
                    primary=computed,
                )
                if alt is not None and alt.reachable:
                    alt_geojson = alt.route_geojson
                    alt_dist_km = alt.road_distance_km
                    alt_time_min = alt.estimated_travel_time_min

            area_routed += 1
            total_routed += 1
            if computed.road_distance_km is not None:
                total_road_km += computed.road_distance_km
            if computed.estimated_travel_time_min is not None:
                travel_times_min.append(computed.estimated_travel_time_min)

            area_routes.append(
                FacilityRouteResult(
                    facility_id=fid,
                    facility_name=fac["facility_name"],
                    facility_type=ftype,
                    latitude=lat,
                    longitude=lon,
                    phase_h_distance_km=fac["phase_h_distance_km"],
                    allocated_resources=fac["allocated_resources"],
                    total_allocated_units=fac["total_allocated_units"],
                    status="routed",
                    status_reason=computed.reason,
                    road_distance_km=computed.road_distance_km,
                    estimated_travel_time_min=computed.estimated_travel_time_min,
                    route_geojson=computed.route_geojson,
                    alternative_route_geojson=alt_geojson,
                    alternative_distance_km=alt_dist_km,
                    alternative_travel_time_min=alt_time_min,
                    road_names=computed.road_names or [],
                    highway_types=computed.highway_types or [],
                    edge_count=computed.edge_count,
                    node_path_length=computed.node_path_length,
                    origin_snap=origin_snap,
                    destination_snap=dest_snap,
                )
            )

        area_results.append(
            AreaGisRoutingResult(
                area_id=area_id,
                area_name=area_alloc["area_name"],
                intersection_percentage=float(area_alloc["intersection_percentage"]),
                estimated_affected_population=int(area_alloc["estimated_affected_population"]),
                estimated_affected_houses=int(area_alloc["estimated_affected_houses"]),
                area_polygon_geojson=area_geojson,
                origin_point=origin_snap,
                routes=area_routes,
                routed_count=area_routed,
                excluded_count=area_excluded,
                unreachable_count=area_unreachable,
            )
        )

    if not area_results:
        limitation_notes.append(
            "No saved geographical areas intersect this disaster polygon; no local GIS routes were generated."
        )
    if excluded_facility_names:
        limitation_notes.append(
            f"{len(excluded_facility_names)} Phase H assigned facility/facilities lie outside the local "
            f"{bundle.buffer_meters / 1000.0:.2f} km buffered area coverage and were excluded from local "
            f"street-level routing: {', '.join(sorted(excluded_facility_names))}."
        )
    if blocked_edges_removed > 0:
        limitation_notes.append(
            f"{blocked_edges_removed} road edge(s) intersecting {len(blocked_overlays)} active blocked-road "
            f"polygon(s) were excluded from the routing graph."
        )

    avg_time = (
        round(sum(travel_times_min) / len(travel_times_min), 2)
        if travel_times_min
        else None
    )

    response = GisRouteResponse(
        disaster_id=int(disaster["id"]),
        incident_name=disaster["incident_name"],
        disaster_type=disaster["disaster_type"],
        disaster_severity=disaster.get("severity"),
        disaster_magnitude=disaster.get("magnitude"),
        disaster_polygon_geojson=disaster["polygon_geojson"],
        network=NetworkCoverageSummary(
            areas_included=bundle.areas_included,
            buffer_meters=bundle.buffer_meters,
            coverage_polygon_geojson=bundle.coverage_geojson,
            cache_hit=bundle.cache_hit,
            cache_file=bundle.cache_file,
            node_count=bundle.node_count,
            edge_count=bundle.edge_count,
            total_road_length_km=bundle.total_road_length_km,
            blocked_edges_removed=blocked_edges_removed,
        ),
        blocked_roads=blocked_overlays,
        areas=area_results,
        summary=GisRoutingSummary(
            areas_affected=len(area_results),
            total_facility_assignments=total_assignments,
            routed_count=total_routed,
            excluded_out_of_coverage_count=total_excluded,
            unreachable_count=total_unreachable,
            total_road_distance_km=round(total_road_km, 3),
            avg_travel_time_min=avg_time,
        ),
        methodology_note=(
            "Routes are calculated strictly over the local OSMnx drivable OpenStreetMap road network "
            f"covering the saved areas ({', '.join(bundle.areas_included)}) plus a "
            f"{bundle.buffer_meters / 1000.0:.2f} km buffer. Affected-area origins are snapped to active "
            "road nodes inside the affected disaster zone/area. Destinations are strictly sourced from "
            "Phase H resource allocations and routed via admissible A* minimizing road-class travel time."
        ),
        limitation_notes=limitation_notes,
    )
    return response.model_dump()
