from fastapi import APIRouter, HTTPException, Header, Depends
from backend.app.schemas.hospital.hospital import (
    HospitalCreate,
    HospitalResponse,
    HospitalAvailabilityUpdate,
)
from backend.app.services.hospital.hospital_service import (
    register_hospital,
    get_pending_hospitals,
    get_approved_hospitals,
    approve_hospital,
    reject_hospital,
    fetch_hospital_by_id,
    fetch_hospital_by_management_key,
    update_live_availability,
    fetch_hospital_history,
    generate_management_key_for_hospital,
)

router = APIRouter(prefix="/api/v1/hospitals", tags=["Hospitals"])

ADMIN_KEY = "resqai-admin-2026"

def verify_admin(x_admin_key: str = Header(None)):
    if x_admin_key != ADMIN_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized. Invalid Admin Key.")


# ---------- LITERAL ROUTES (must be defined BEFORE /{hospital_id}) ----------

@router.post("/register", status_code=201)
def register(data: HospitalCreate):
    hospital_id = register_hospital(data)
    return {"message": "Hospital registered successfully. Pending approval.", "hospital_id": hospital_id}


@router.get("/approved", response_model=list[HospitalResponse])
def get_approved():
    return get_approved_hospitals()


@router.get("/pending", response_model=list[HospitalResponse], dependencies=[Depends(verify_admin)])
def get_pending():
    return get_pending_hospitals()


@router.get("/me")
def get_my_hospital(x_management_key: str = Header(None, alias="x-management-key")):
    """Return the hospital matching the provided management key."""
    if not x_management_key:
        raise HTTPException(status_code=401, detail="Missing management key.")
    hospital = fetch_hospital_by_management_key(x_management_key)
    if hospital is None:
        raise HTTPException(status_code=401, detail="Invalid management key.")
    hospital.pop("management_key", None)
    return hospital


# ---------- DYNAMIC ROUTES ----------

@router.get("/{hospital_id}")
def get_hospital_details(hospital_id: int):
    record = fetch_hospital_by_id(hospital_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    record.pop("management_key", None)
    return record


@router.patch("/{hospital_id}/approve", dependencies=[Depends(verify_admin)])
def approve(hospital_id: int):
    if approve_hospital(hospital_id):
        return {"message": "Hospital approved successfully."}
    raise HTTPException(status_code=404, detail="Hospital not found.")


@router.patch("/{hospital_id}/reject", dependencies=[Depends(verify_admin)])
def reject(hospital_id: int, reason: str = "Information incomplete"):
    if reject_hospital(hospital_id, reason):
        return {"message": "Hospital rejected."}
    raise HTTPException(status_code=404, detail="Hospital not found.")


@router.patch("/{hospital_id}/availability")
def update_availability(
    hospital_id: int,
    data: HospitalAvailabilityUpdate,
    x_management_key: str = Header(None, alias="x-management-key"),
):
    if not x_management_key:
        raise HTTPException(status_code=401, detail="Missing management key.")
    hospital = fetch_hospital_by_management_key(x_management_key)
    if hospital is None:
        raise HTTPException(status_code=401, detail="Invalid management key.")
    if hospital["id"] != hospital_id:
        raise HTTPException(status_code=403, detail="Key does not match this hospital.")

    updated = update_live_availability(
        hospital_id=hospital_id,
        available_beds=data.available_beds,
        available_icu_beds=data.available_icu_beds,
        ambulance_count=data.ambulance_count,
        medical_staff=data.medical_staff,
        updated_by=data.updated_by or hospital["hospital_name"],
    )
    if not updated:
        raise HTTPException(status_code=400, detail="Update failed.")
    return {"message": "Availability updated successfully."}


@router.get("/{hospital_id}/history", dependencies=[Depends(verify_admin)])
def get_availability_history(hospital_id: int):
    hospital = fetch_hospital_by_id(hospital_id)
    if hospital is None:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    return fetch_hospital_history(hospital_id)


@router.post("/{hospital_id}/generate-key", dependencies=[Depends(verify_admin)])
def generate_key(hospital_id: int):
    hospital = fetch_hospital_by_id(hospital_id)
    if hospital is None:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    if hospital["approval_status"] != "APPROVED":
        raise HTTPException(status_code=400, detail="Only approved hospitals can be assigned a key.")
    new_key = generate_management_key_for_hospital(hospital_id)
    return {
        "hospital_id": hospital_id,
        "hospital_name": hospital["hospital_name"],
        "management_key": new_key,
        "note": "Share this key with the hospital admin. It will not be shown again.",
    }