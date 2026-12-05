from database.hospital.hospital_repository import (
    insert_hospital, get_hospitals_by_status, update_hospital_status
)
from backend.app.schemas.hospital.hospital import HospitalCreate, HospitalResponse

def register_hospital(data: HospitalCreate) -> int:
    record = data.model_dump()
    return insert_hospital(record)

def get_pending_hospitals() -> list[HospitalResponse]:
    records = get_hospitals_by_status("PENDING")
    return [HospitalResponse.model_validate(r) for r in records]

def get_approved_hospitals() -> list[HospitalResponse]:
    records = get_hospitals_by_status("APPROVED")
    return [HospitalResponse.model_validate(r) for r in records]

def approve_hospital(hospital_id: int) -> bool:
    return update_hospital_status(hospital_id, "APPROVED")

def reject_hospital(hospital_id: int, reason: str) -> bool:
    return update_hospital_status(hospital_id, "REJECTED", reason)

import secrets
from database.hospital.hospital_repository import (
    get_hospital_by_id as repo_get_hospital_by_id,
    get_hospital_by_management_key as repo_get_by_management_key,
    update_hospital_availability as repo_update_availability,
    get_hospital_history as repo_get_history,
    set_hospital_management_key as repo_set_management_key,
)


def fetch_hospital_by_id(hospital_id: int) -> dict | None:
    """Return the raw hospital record (includes management_key for admin use)."""
    return repo_get_hospital_by_id(hospital_id)


def fetch_hospital_by_management_key(management_key: str) -> dict | None:
    """Return a hospital record matching the given management key."""
    return repo_get_by_management_key(management_key)


def update_live_availability(
    hospital_id: int,
    available_beds: int | None,
    available_icu_beds: int | None,
    ambulance_count: int | None,
    medical_staff: int | None,
    updated_by: str | None,
) -> bool:
    """Update live availability and record a history row."""
    return repo_update_availability(
        hospital_id=hospital_id,
        available_beds=available_beds,
        available_icu_beds=available_icu_beds,
        ambulance_count=ambulance_count,
        medical_staff=medical_staff,
        updated_by=updated_by,
    )


def fetch_hospital_history(hospital_id: int) -> list[dict]:
    """Return availability history for a hospital."""
    return repo_get_history(hospital_id)


def generate_management_key_for_hospital(hospital_id: int) -> str:
    """
    Generate a secure random management key, save it, and return it.
    NDMA admin shares this key with the hospital admin after approval.
    """
    new_key = secrets.token_urlsafe(24)  # ~32 character URL-safe string
    repo_set_management_key(hospital_id, new_key)
    return new_key