from fastapi import APIRouter, HTTPException
from backend.app.services.shivamogga.routing_service import calculate_route, RouteRequest

router = APIRouter(
    prefix="/api/v1/gis/shivamogga",
    tags=["Shivamogga Routing"]
)

@router.post("/route")
def get_route(req: RouteRequest):
    result = calculate_route(req)
    if not result["found"]:
        raise HTTPException(status_code=404, detail=result["message"])
    return result