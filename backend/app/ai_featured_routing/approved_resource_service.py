"""
Approved resource registration service.
Saves hospitals and shelters directly with approval_status='APPROVED'.
No approval workflow. No PENDING state.
"""

from database.hospital.hospital_repository import insert_hospital, get_hospital_by_id
from database.shelter.shelter_repository import insert_shelter, get_shelter_by_id


def create_approved_hospital(payload) -> dict:
    record = payload.model_dump()
    new_id = insert_hospital(record, approval_status="APPROVED")
    saved = get_hospital_by_id(new_id)
    if saved is None:
        raise RuntimeError(f"Hospital inserted (id={new_id}) but could not be read back.")
    return saved


def create_approved_shelter(payload) -> dict:
    record = payload.model_dump()
    new_id = insert_shelter(record, approval_status="APPROVED")
    saved = get_shelter_by_id(new_id)
    if saved is None:
        raise RuntimeError(f"Shelter inserted (id={new_id}) but could not be read back.")
    return saved