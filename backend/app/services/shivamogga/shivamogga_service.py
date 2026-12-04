from database.connection import get_connection
from database.shivamogga.shivamogga_repository import (
    get_shivamogga_landslides,
    get_shivamogga_landslide_areas,
    get_shivamogga_hospitals
)

def fetch_landslides(grouped: bool = False, limit: int = 1000) -> dict:
    """
    Fetch Shivamogga landslides. 
    If grouped=True, returns area rankings and the raw records.
    """
    if grouped:
        areas = get_shivamogga_landslide_areas()
        records = get_shivamogga_landslides(limit=limit)
        return {
            "areas": areas,
            "records": records
        }
    else:
        records = get_shivamogga_landslides(limit=limit)
        return {
            "count": len(records),
            "records": records
        }

def fetch_hospitals() -> dict:
    """Fetch Shivamogga OSM hospitals."""
    records = get_shivamogga_hospitals()
    return {
        "count": len(records),
        "hospitals": records
    }

def fetch_emergency_services() -> dict:
    conn = get_connection() # Make sure to import this
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM shivamogga_emergency_services")
        records = cursor.fetchall()
        return {"count": len(records), "services": records}
    finally:
        cursor.close()
        conn.close()