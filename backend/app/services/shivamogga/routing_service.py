from pydantic import BaseModel
from gis.integrations.mysql_loader import load_shivamogga_road_network
from gis.integrations.location_mapper import map_locations_to_osm_nodes
from gis.routing.routing_service import RoutingService
from gis.routing.osm_geometry import get_osm_route_geometry

# Load the graph once when the module is imported (cached in memory)
print("Initializing Shivamogga routing graph...")
SHIVAMOGGA_NETWORK = load_shivamogga_road_network()
ROUTER = RoutingService(SHIVAMOGGA_NETWORK)

class RouteRequest(BaseModel):
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float

def calculate_route(req: RouteRequest) -> dict:
    # 1. Map the coordinates to the nearest road nodes
    # We use a 2000m max snap distance to prevent routing to a road that's miles away
    locations = [
        {"location_id": "start", "latitude": req.start_lat, "longitude": req.start_lon},
        {"location_id": "end", "latitude": req.end_lat, "longitude": req.end_lon}
    ]
    
    try:
        mapped = map_locations_to_osm_nodes(
            locations, 
            SHIVAMOGGA_NETWORK, 
            max_snap_distance_m=2000.0, 
            mark_out_of_range=False
        )
    except ValueError as e:
        return {"found": False, "message": f"Coordinate mapping failed: {str(e)}"}

    start_node = mapped[0]["node_id"]
    end_node = mapped[1]["node_id"]

    # 2. Run A*
    result = ROUTER.get_route(start_node, end_node, optimize_by="travel_time_min")

    if not result["found"]:
        return {"found": False, "message": result["message"]}

    # 3. Reconstruct the geometry for Leaflet
    coordinates = get_osm_route_geometry(
        path=result["path"],
        edge_indices=result["edge_indices"],
        network=SHIVAMOGGA_NETWORK
    )

    # 4. Calculate total distance (we can sum the distance_km of the edges)
    total_distance_km = 0.0
    for edge_idx in result["edge_indices"]:
        edge = SHIVAMOGGA_NETWORK.edges[edge_idx]
        total_distance_km += edge.distance_km

    return {
        "found": True,
        "distance_km": round(total_distance_km, 2),
        "travel_time_min": round(result["total_cost"], 1),
        "coordinates": coordinates,
        "snap_distances": {
            "start_m": mapped[0]["osm_snap_distance_m"],
            "end_m": mapped[1]["osm_snap_distance_m"]
        }
    }