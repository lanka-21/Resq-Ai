import httpx
from pydantic import BaseModel

class RouteRequest(BaseModel):
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float

def calculate_route(req: RouteRequest) -> dict:
    # OSRM is 100% free and requires NO API key.
    # It uses [longitude, latitude] format.
    url = f"http://router.project-osrm.org/route/v1/driving/{req.start_lon},{req.start_lat};{req.end_lon},{req.end_lat}?overview=full&geometries=geojson"

    try:
        # Make the HTTP request to the free OSRM server
        response = httpx.get(url, timeout=10.0)
        response.raise_for_status()
        data = response.json()

        # Check if a route was found
        if data.get("code") != "Ok":
            return {"found": False, "message": "No route found between these locations."}

        # Extract the actual road geometry
        route = data["routes"][0]
        coordinates = [
            {"latitude": lat, "longitude": lon} 
            for lon, lat in route["geometry"]["coordinates"]
        ]
        
        # Extract distance (meters) and time (seconds)
        distance_km = round(route["distance"] / 1000.0, 2)
        travel_time_min = round(route["duration"] / 60.0, 1)

        return {
            "found": True,
            "distance_km": distance_km,
            "travel_time_min": travel_time_min,
            "coordinates": coordinates
        }
    except Exception as e:
        return {"found": False, "message": f"Free OSRM Routing Error: {str(e)}"}