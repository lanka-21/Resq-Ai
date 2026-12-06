"""
Repository layer for AI-Featured Routing areas.
Follows the exact same conventions as hospital_repository.py, shelter_repository.py.
Only handles the ai_routing_areas table. No other table is touched.
"""

import json
from database.connection import get_connection


# ============================================================
# INSERT
# ============================================================
def insert_area(record: dict) -> int:
    """
    Insert a new geographical area with its polygon, population data and metadata.
    Returns the auto-generated area id.
    """
    query = """
        INSERT INTO ai_routing_areas (
            area_name,
            polygon_geojson,
            total_houses,
            total_population,
            data_source,
            last_updated
        ) VALUES (
            %(area_name)s,
            %(polygon_geojson)s,
            %(total_houses)s,
            %(total_population)s,
            %(data_source)s,
            %(last_updated)s
        )
    """

    # MySQL JSON column expects a JSON string, not a dict
    payload = dict(record)
    payload["polygon_geojson"] = json.dumps(record["polygon_geojson"])

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, payload)
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# ============================================================
# SELECT ALL
# ============================================================
def get_all_areas() -> list[dict]:
    """
    Return all saved areas, newest first.
    Polygon geometry is parsed from JSON string into a dict for the response.
    """
    query = """
        SELECT
            id,
            area_name,
            polygon_geojson,
            total_houses,
            total_population,
            data_source,
            last_updated,
            created_at,
            updated_at
        FROM ai_routing_areas
        ORDER BY created_at DESC
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        rows = cursor.fetchall()

        # Parse the JSON column into a Python dict for the API response
        for row in rows:
            raw = row.get("polygon_geojson")
            if isinstance(raw, str):
                row["polygon_geojson"] = json.loads(raw)
            # If MySQL driver already returned it as a dict (rare), leave it

        return rows
    finally:
        cursor.close()
        connection.close()


# ============================================================
# SELECT ONE
# ============================================================
def get_area_by_id(area_id: int) -> dict | None:
    """Return a single area by id, or None if not found."""
    query = """
        SELECT
            id,
            area_name,
            polygon_geojson,
            total_houses,
            total_population,
            data_source,
            last_updated,
            created_at,
            updated_at
        FROM ai_routing_areas
        WHERE id = %s
        LIMIT 1
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (area_id,))
        row = cursor.fetchone()

        if row is None:
            return None

        raw = row.get("polygon_geojson")
        if isinstance(raw, str):
            row["polygon_geojson"] = json.loads(raw)

        return row
    finally:
        cursor.close()
        connection.close()


# ============================================================
# DELETE
# ============================================================
def delete_area(area_id: int) -> bool:
    """
    Delete a single area by id.
    Returns True if the row existed and was deleted, False otherwise.
    """
    query = "DELETE FROM ai_routing_areas WHERE id = %s"
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (area_id,))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# ============================================================
# DISASTER INCIDENTS
# ============================================================

def insert_disaster(record: dict) -> int:
    """
    Insert a new disaster (landslide or earthquake) with its polygon and metadata.
    Returns the new disaster id.
    """
    query = """
        INSERT INTO ai_routing_disasters (
            incident_name,
            disaster_type,
            description,
            severity,
            magnitude,
            polygon_geojson,
            status,
            authority_remarks,
            occurred_at
        ) VALUES (
            %(incident_name)s,
            %(disaster_type)s,
            %(description)s,
            %(severity)s,
            %(magnitude)s,
            %(polygon_geojson)s,
            %(status)s,
            %(authority_remarks)s,
            %(occurred_at)s
        )
    """
    payload = dict(record)
    payload["polygon_geojson"] = json.dumps(record["polygon_geojson"])
    payload.setdefault("status", "ACTIVE")

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, payload)
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_all_disasters() -> list[dict]:
    """Return all disasters, newest first."""
    query = """
        SELECT
            id, incident_name, disaster_type, description, severity,
            magnitude, polygon_geojson, status, authority_remarks,
            occurred_at, created_at, updated_at
        FROM ai_routing_disasters
        ORDER BY created_at DESC
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        rows = cursor.fetchall()
        for row in rows:
            raw = row.get("polygon_geojson")
            if isinstance(raw, str):
                row["polygon_geojson"] = json.loads(raw)
        return rows
    finally:
        cursor.close()
        connection.close()


def get_disaster_by_id(disaster_id: int) -> dict | None:
    """Return a single disaster by id."""
    query = """
        SELECT
            id, incident_name, disaster_type, description, severity,
            magnitude, polygon_geojson, status, authority_remarks,
            occurred_at, created_at, updated_at
        FROM ai_routing_disasters
        WHERE id = %s
        LIMIT 1
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, (disaster_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        raw = row.get("polygon_geojson")
        if isinstance(raw, str):
            row["polygon_geojson"] = json.loads(raw)
        return row
    finally:
        cursor.close()
        connection.close()


def delete_disaster(disaster_id: int) -> bool:
    """
    Delete a disaster by id.
    Cascades to any blocked roads referencing it (FK ON DELETE CASCADE).
    """
    query = "DELETE FROM ai_routing_disasters WHERE id = %s"
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (disaster_id,))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# ============================================================
# BLOCKED ROADS / OBSTACLE REGIONS
# ============================================================

def insert_blocked_road(record: dict) -> int:
    """
    Insert a new blocked road / obstacle region polygon.
    Returns the new blocked-road id.
    """
    query = """
        INSERT INTO ai_routing_blocked_roads (
            disaster_id,
            polygon_geojson,
            reason
        ) VALUES (
            %(disaster_id)s,
            %(polygon_geojson)s,
            %(reason)s
        )
    """
    payload = dict(record)
    payload["polygon_geojson"] = json.dumps(record["polygon_geojson"])

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, payload)
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_all_blocked_roads() -> list[dict]:
    """Return all blocked roads, newest first."""
    query = """
        SELECT id, disaster_id, polygon_geojson, reason, created_at
        FROM ai_routing_blocked_roads
        ORDER BY created_at DESC
    """
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        rows = cursor.fetchall()
        for row in rows:
            raw = row.get("polygon_geojson")
            if isinstance(raw, str):
                row["polygon_geojson"] = json.loads(raw)
        return rows
    finally:
        cursor.close()
        connection.close()


def delete_blocked_road(blocked_road_id: int) -> bool:
    """Delete a blocked road by id."""
    query = "DELETE FROM ai_routing_blocked_roads WHERE id = %s"
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(query, (blocked_road_id,))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()