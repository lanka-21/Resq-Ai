"""
Service layer for AI-Featured Routing areas.
Converts Pydantic models ↔ repository dicts, and orchestrates database operations.
No HTTP knowledge. No SQL. Only business logic.
"""

from backend.app.ai_featured_routing.schemas import AreaCreate
from backend.app.ai_featured_routing.repository import (
    insert_area,
    get_all_areas,
    get_area_by_id,
    delete_area,
)


# ============================================================
# CREATE
# ============================================================
def create_area(payload: AreaCreate) -> dict:
    """
    Convert the validated Pydantic model to a DB-ready dict,
    insert it, and return the saved row as a dict.
    """
    # Convert Pydantic model to dict
    record = payload.model_dump()

    # `last_updated` may be a `date` object; MySQL accepts it directly.
    # `polygon_geojson` is a dict — the repository will JSON-encode it.

    new_id = insert_area(record)

    # Read back the saved row (with parsed polygon and timestamps)
    saved = get_area_by_id(new_id)
    if saved is None:
        raise RuntimeError(
            f"Area was inserted (id={new_id}) but could not be read back."
        )
    return saved


# ============================================================
# READ ALL
# ============================================================
def list_areas() -> list[dict]:
    """Return all saved areas."""
    return get_all_areas()


# ============================================================
# READ ONE
# ============================================================
def get_area(area_id: int) -> dict | None:
    """Return a single area by id, or None."""
    return get_area_by_id(area_id)


# ============================================================
# DELETE
# ============================================================
def remove_area(area_id: int) -> bool:
    """
    Delete an area.
    Returns True if deleted, False if not found.
    """
    return delete_area(area_id)


# ============================================================
# DISASTER INCIDENTS
# ============================================================

from backend.app.ai_featured_routing.schemas import (
    DisasterCreate,
    BlockedRoadCreate,
)
from backend.app.ai_featured_routing.repository import (
    insert_disaster,
    get_all_disasters,
    get_disaster_by_id,
    delete_disaster,
    insert_blocked_road,
    get_all_blocked_roads,
    delete_blocked_road,
)


def create_disaster(payload: DisasterCreate) -> dict:
    """
    Convert the validated disaster payload to a DB dict,
    insert it, and return the saved row.
    """
    record = payload.model_dump()

    # Ensure status defaults to ACTIVE if not provided
    if "status" not in record or not record.get("status"):
        record["status"] = "ACTIVE"

    new_id = insert_disaster(record)

    saved = get_disaster_by_id(new_id)
    if saved is None:
        raise RuntimeError(
            f"Disaster was inserted (id={new_id}) but could not be read back."
        )
    return saved


def list_disasters() -> list[dict]:
    """Return all disaster incidents."""
    return get_all_disasters()


def get_disaster(disaster_id: int) -> dict | None:
    """Return a single disaster by id, or None."""
    return get_disaster_by_id(disaster_id)


def remove_disaster(disaster_id: int) -> bool:
    """
    Delete a disaster.
    Cascades to blocked roads referencing it (FK ON DELETE CASCADE).
    """
    return delete_disaster(disaster_id)


# ============================================================
# BLOCKED ROADS / OBSTACLE REGIONS
# ============================================================

def create_blocked_road(payload: BlockedRoadCreate) -> dict:
    """
    Convert the validated blocked-road payload to a DB dict,
    insert it, and return the saved row.
    """
    record = payload.model_dump()
    new_id = insert_blocked_road(record)

    # Read back by scanning (no dedicated getter yet; use list filter)
    rows = get_all_blocked_roads()
    for row in rows:
        if row["id"] == new_id:
            return row

    raise RuntimeError(
        f"Blocked road was inserted (id={new_id}) but could not be read back."
    )


def list_blocked_roads() -> list[dict]:
    """Return all blocked roads."""
    return get_all_blocked_roads()


def remove_blocked_road(blocked_road_id: int) -> bool:
    """Delete a blocked road."""
    return delete_blocked_road(blocked_road_id)