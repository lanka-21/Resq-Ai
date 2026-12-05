from fastapi import APIRouter, HTTPException, Header, Depends
from backend.app.schemas.shelter.shelter import (
    ShelterCreate,
    ShelterResponse,
    ShelterAvailabilityUpdate,
)
from backend.app.services.shelter.shelter_service import (
    register_shelter,
    get_pending_shelters,
    get_approved_shelters,
    approve_shelter,
    reject_shelter,
    fetch_shelter_by_id,
    fetch_shelter_by_management_key,
    update_live_shelter_availability,
    fetch_shelter_history,
    generate_management_key_for_shelter,
)

router = APIRouter(prefix="/api/v1/shelters", tags=["Shelters"])

ADMIN_KEY = "resqai-admin-2026"


def verify_admin(x_admin_key: str = Header(None)):
    if x_admin_key != ADMIN_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized. Invalid Admin Key.")


# ============================================================
# LITERAL ROUTES (must be defined BEFORE /{shelter_id})
# ============================================================

@router.post("/register", status_code=201)
def register(data: ShelterCreate):
    """Register a new shelter. Returns shelter ID. Pending approval."""
    shelter_id = register_shelter(data)
    return {"message": "Shelter registered successfully. Pending approval.", "shelter_id": shelter_id}


@router.get("/approved", response_model=list[ShelterResponse])
def get_approved():
    """Return all approved shelters (public)."""
    return get_approved_shelters()


@router.get("/pending", response_model=list[ShelterResponse], dependencies=[Depends(verify_admin)])
def get_pending():
    """Return all pending shelters (admin only)."""
    return get_pending_shelters()


@router.get("/me")
def get_my_shelter(x_management_key: str = Header(None, alias="x-management-key")):
    """Return the shelter matching the given management key."""
    if not x_management_key:
        raise HTTPException(status_code=401, detail="Missing management key.")
    shelter = fetch_shelter_by_management_key(x_management_key)
    if shelter is None:
        raise HTTPException(status_code=401, detail="Invalid management key.")
    shelter.pop("management_key", None)
    return shelter


# ============================================================
# DYNAMIC ROUTES
# ============================================================

@router.get("/{shelter_id}")
def get_shelter_details(shelter_id: int):
    """Public shelter details (no management key returned)."""
    record = fetch_shelter_by_id(shelter_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Shelter not found.")
    record.pop("management_key", None)
    return record


@router.patch("/{shelter_id}/approve", dependencies=[Depends(verify_admin)])
def approve(shelter_id: int):
    if approve_shelter(shelter_id):
        return {"message": "Shelter approved successfully."}
    raise HTTPException(status_code=404, detail="Shelter not found.")


@router.patch("/{shelter_id}/reject", dependencies=[Depends(verify_admin)])
def reject(shelter_id: int, reason: str = "Information incomplete"):
    if reject_shelter(shelter_id, reason):
        return {"message": "Shelter rejected."}
    raise HTTPException(status_code=404, detail="Shelter not found.")


@router.patch("/{shelter_id}/availability")
def update_availability(
    shelter_id: int,
    data: ShelterAvailabilityUpdate,
    x_management_key: str = Header(None, alias="x-management-key"),
):
    """Update live availability. Requires shelter's management key."""
    if not x_management_key:
        raise HTTPException(status_code=401, detail="Missing management key.")
    shelter = fetch_shelter_by_management_key(x_management_key)
    if shelter is None:
        raise HTTPException(status_code=401, detail="Invalid management key.")
    if shelter["id"] != shelter_id:
        raise HTTPException(status_code=403, detail="Key does not match this shelter.")

    updated = update_live_shelter_availability(
        shelter_id=shelter_id,
        available_capacity=data.available_capacity,
        available_rooms=data.available_rooms,
        food_status=data.food_status,
        water_status=data.water_status,
        sanitation_status=data.sanitation_status,
        operational_status=data.operational_status,
        updated_by=data.updated_by or shelter["shelter_name"],
    )
    if not updated:
        raise HTTPException(status_code=400, detail="Update failed.")
    return {"message": "Shelter availability updated successfully."}


@router.get("/{shelter_id}/history", dependencies=[Depends(verify_admin)])
def get_availability_history(shelter_id: int):
    shelter = fetch_shelter_by_id(shelter_id)
    if shelter is None:
        raise HTTPException(status_code=404, detail="Shelter not found.")
    return fetch_shelter_history(shelter_id)


@router.post("/{shelter_id}/generate-key", dependencies=[Depends(verify_admin)])
def generate_key(shelter_id: int):
    shelter = fetch_shelter_by_id(shelter_id)
    if shelter is None:
        raise HTTPException(status_code=404, detail="Shelter not found.")
    if shelter["approval_status"] != "APPROVED":
        raise HTTPException(status_code=400, detail="Only approved shelters can be assigned a key.")
    new_key = generate_management_key_for_shelter(shelter_id)
    return {
        "shelter_id": shelter_id,
        "shelter_name": shelter["shelter_name"],
        "management_key": new_key,
        "note": "Share this key with the shelter admin. It will not be shown again.",
    }