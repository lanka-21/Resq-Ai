from database.connection import get_connection


# ==========================================
# LANDSLIDE REPOSITORY
# ==========================================

def get_shivamogga_landslides(limit: int = 1000) -> list[dict]:
    """Retrieve all Shivamogga landslide records from MySQL."""
    if not 1 <= limit <= 5000:
        raise ValueError("limit must be between 1 and 5000")

    query = """
        SELECT
            id, source_record_id, latitude, longitude, district, location_name, 
            toposheet, activity, style, slide_type, material_type, volume_cum
        FROM shivamogga_landslides
        ORDER BY source_record_id DESC
        LIMIT %s
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (limit,))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_shivamogga_landslide_areas() -> list[dict]:
    """
    Group landslides by location_name (area) and count them.
    Returns areas sorted by highest record count first.
    """
    query = """
        SELECT 
            COALESCE(NULLIF(location_name, ''), toposheet, 'Unknown Area') AS area_name,
            COUNT(*) as record_count
        FROM shivamogga_landslides
        GROUP BY area_name
        ORDER BY record_count DESC
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


# ==========================================
# HOSPITAL REPOSITORY
# ==========================================

def get_shivamogga_hospitals() -> list[dict]:
    """Retrieve all Shivamogga OSM hospitals from MySQL."""
    query = """
        SELECT 
            osm_id, name, latitude, longitude, amenity, healthcare, address
        FROM shivamogga_osm_hospitals
        ORDER BY name ASC
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()