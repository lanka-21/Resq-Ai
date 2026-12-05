import secrets
from database.shelter.shelter_repository import (
    insert_shelter,
    get_shelters_by_status,
    get_shelter_by_id as repo_get_shelter_by_id,
    get_shelter_by_management_key as repo_get_shelter_by_key,
    update_shelter_status as repo_update_status,
    update_shelter_availability as repo_update_availability,
    get_shelter_history as repo_get_history,
    set_shelter_management_key as repo_set_key,
)
from backend.app.schemas.shelter.shelter import (
    ShelterCreate,
    ShelterResponse,
    ShelterAvailabilityUpdate,
)


# ------------------------------------------------
# REGISTRATION
# ------------------------------------------------
def register_shelter(data: ShelterCreate) -> int:
    """Register a new shelter. Returns the new shelter ID."""
    record = data.model_dump()
    return insert_shelter(record)


# ------------------------------------------------
# LISTS
# ------------------------------------------------
def get_pending_shelters() -> list[ShelterResponse]:
    records = get_shelters_by_status("PENDING")
    return [ShelterResponse.model_validate(r) for r in records]


def get_approved_shelters() -> list[ShelterResponse]:
    records = get_shelters_by_status("APPROVED")
    return [ShelterResponse.model_validate(r) for r in records]


# ------------------------------------------------
# FETCH INDIVIDUAL
# ------------------------------------------------
def fetch_shelter_by_id(shelter_id: int) -> dict | None:
    return repo_get_shelter_by_id(shelter_id)


def fetch_shelter_by_management_key(management_key: str) -> dict | None:
    return repo_get_shelter_by_key(management_key)


# ------------------------------------------------
# APPROVE / REJECT
# ------------------------------------------------
def approve_shelter(shelter_id: int) -> bool:
    return repo_update_status(shelter_id, "APPROVED")


def reject_shelter(shelter_id: int, reason: str) -> bool:
    return repo_update_status(shelter_id, "REJECTED", reason)


# ------------------------------------------------
# LIVE AVAILABILITY UPDATE
# ------------------------------------------------
def update_live_shelter_availability(
    shelter_id: int,
    available_capacity: int | None,
    available_rooms: int | None,
    food_status: str | None,
    water_status: str | None,
    sanitation_status: str | None,
    operational_status: str | None,
    updated_by: str | None,
) -> bool:
    return repo_update_availability(
        shelter_id=shelter_id,
        available_capacity=available_capacity,
        available_rooms=available_rooms,
        food_status=food_status,
        water_status=water_status,
        sanitation_status=sanitation_status,
        operational_status=operational_status,
        updated_by=updated_by,
    )


# ------------------------------------------------
# HISTORY
# ------------------------------------------------
def fetch_shelter_history(shelter_id: int) -> list[dict]:
    return repo_get_history(shelter_id)


# ------------------------------------------------
# MANAGEMENT KEY
# ------------------------------------------------
def generate_management_key_for_shelter(shelter_id: int) -> str:
    """
    Generate a secure random management key, save it, and return it.
    NDMA admin shares this key with the shelter admin after approval.
    """
    new_key = secrets.token_urlsafe(24)  # ~32-char URL-safe string
    repo_set_key(shelter_id, new_key)
    return new_key