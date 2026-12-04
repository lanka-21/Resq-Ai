from backend.app.services.shivamogga.shivamogga_service import fetch_emergency_services

from fastapi import APIRouter, Query
from backend.app.services.shivamogga.shivamogga_service import fetch_landslides, fetch_hospitals

router = APIRouter(
    prefix="/api/v1/gis/shivamogga",
    tags=["Shivamogga GIS Data"]
)

@router.get("/landslides")
def get_landslides(
    grouped: bool = Query(False, description="Set true to get area rankings"),
    limit: int = Query(1000, description="Max records to return")
):
    """Return Shivamogga landslide records, optionally grouped by area."""
    return fetch_landslides(grouped=grouped, limit=limit)


@router.get("/hospitals")
def get_hospitals():
    """Return Shivamogga OSM hospital records."""
    return fetch_hospitals()

@router.get("/emergency-services")
def get_emergency_services():
    return fetch_emergency_services()

from database.connection import get_connection

@router.get("/emergency-services")
def get_emergency_services():
    conn = get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM shivamogga_emergency_services")
        records = cursor.fetchall()
        return {"count": len(records), "services": records}
    finally:
        cursor.close()
        conn.close()