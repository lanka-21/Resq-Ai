from fastapi import APIRouter, HTTPException
from backend.app.services.shivamogga.routing_service import calculate_route, RouteRequest

router = APIRouter(
    prefix="/api/v1/gis/shivamogga",
    tags=["Shivamogga Routing"]
)

@router.post("/route")
def get_route(req: RouteRequest):
    """Calculate a real road-based route between a landslide and a hospital."""
    try:
        result = calculate_route(req)
        if not result["found"]:
            raise HTTPException(status_code=404, detail=result["message"])
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))