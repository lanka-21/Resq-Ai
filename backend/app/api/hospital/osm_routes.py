from fastapi import APIRouter
from database.connection import get_connection

router = APIRouter(prefix="/api/v1/osm-hospitals", tags=["OSM Hospitals"])

@router.get("")
def get_all_osm_hospitals():
    # We only fetch 100 hospitals to keep the map clean
    query = """
        SELECT id, name, hospital_type, latitude, longitude 
        FROM osm_hospitals 
        WHERE hospital_type = 'hospital' 
        LIMIT 100
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()