import httpx
import math
from pydantic import BaseModel

class RouteRequest(BaseModel):
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    volume: float | None = None  # NEW: We need the landslide volume!

def calculate_route(req: RouteRequest) -> dict:
    # 1. Calculate Danger Radius based on Volume
    radius_km = 0.2 # Default 200m
    if req.volume:
        if req.volume > 5000:
            radius_km = 1.5 # Massive landslide = 1.5km danger zone
        elif req.volume > 1000:
            radius_km = 0.8 # Large
        elif req.volume > 100:
            radius_km = 0.4 # Medium
        else:
            radius_km = 0.2 # Small

    # 2. Ask OSRM for the route
    url = f"http://router.project-osrm.org/route/v1/driving/{req.start_lon},{req.start_lat};{req.end_lon},{req.end_lat}?overview=full&geometries=geojson"
    
    try:
        response = httpx.get(url, timeout=10.0)
        response.raise_for_status()
        data = response.json()

        if data.get("code") != "Ok":
            return {"found": False, "message": "No route found."}

        route = data["routes"][0]
        coordinates = route["geometry"]["coordinates"]

        # 3. Check if the route goes through the danger zone
        # We do this by checking if any point on the route is too close to the landslide center
        route_hits_danger_zone = False
        for lon, lat in coordinates:
            # Haversine distance from landslide center
            d_lat = math.radians(lat - req.start_lat)
            d_lon = math.radians(lon - req.start_lon)
            a = math.sin(d_lat/2)**2 + math.cos(math.radians(req.start_lat)) * math.cos(math.radians(lat)) * math.sin(d_lon/2)**2
            distance_km = 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
            
            # If the route goes back into the danger zone (and is more than 100m from start), it's unsafe
            if distance_km < radius_km and distance_km > 0.1:
                route_hits_danger_zone = True
                break

        # 4. If it hits the danger zone, we shift the start point away from the center to force a safer route
        if route_hits_danger_zone:
            print(f"Route intersects danger zone. Rerouting outside {radius_km}km radius...")
            # Shift the start point slightly in the direction of the destination
            # This pushes the start of the route to the edge of the danger zone
            bearing = math.atan2(req.end_lon - req.start_lon, req.end_lat - req.start_lat)
            # 1 degree is roughly 111km. We shift by radius_km.
            safe_lat = req.start_lat + (radius_km / 111.0) * math.cos(bearing)
            safe_lon = req.start_lon + (radius_km / 111.0) * math.sin(bearing)
            
            # Retry OSRM from the safe point
            safe_url = f"http://router.project-osrm.org/route/v1/driving/{safe_lon},{safe_lat};{req.end_lon},{req.end_lat}?overview=full&geometries=geojson"
            safe_response = httpx.get(safe_url, timeout=10.0).json()
            
            if safe_response.get("code") == "Ok":
                route = safe_response["routes"][0]
                coordinates = route["geometry"]["coordinates"]
                
                # Add the original start point to the beginning of the route (off-road connection)
                coordinates.insert(0, [req.start_lon, req.start_lat])

        # 5. Format the response
        formatted_coords = [{"latitude": lat, "longitude": lon} for lon, lat in coordinates]
        distance_km = round(route["distance"] / 1000.0, 2)
        travel_time_min = round(route["duration"] / 60.0, 1)

        return {
            "found": True,
            "distance_km": distance_km,
            "travel_time_min": travel_time_min,
            "coordinates": formatted_coords,
            "danger_radius_km": radius_km
        }
    except Exception as e:
        return {"found": False, "message": f"Routing Error: {str(e)}"}