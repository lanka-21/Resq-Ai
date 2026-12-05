from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class HospitalBase(BaseModel):
    # ---- Existing required fields (unchanged) ----
    hospital_name: str = Field(..., min_length=2)
    hospital_type: str
    contact_number: str
    email: str | None = None
    address: str

    # ---- NEW: Location breakdown (optional, existing hospitals unaffected) ----
    state: str | None = None
    district: str | None = None
    city: str | None = None

    # ---- NEW: Emergency contact ----
    emergency_contact: str | None = None

    # ---- NEW: Hospital administrator details ----
    admin_name: str | None = None
    admin_phone: str | None = None
    admin_email: str | None = None

    # ---- Existing capacity fields (unchanged) ----
    total_beds: int = Field(default=0, ge=0)
    icu_beds: int = Field(default=0, ge=0)
    available_beds: int | None = Field(default=None, ge=0)
    available_icu_beds: int | None = Field(default=None, ge=0)

    # ---- NEW: Medical staff count ----
    medical_staff: int | None = Field(default=0, ge=0)

    # ---- Existing facilities, plus NEW specialties and emergency services ----
    facilities: str | None = None
    specialties: str | None = None
    emergency_services: str | None = None

    # ---- Existing ambulance fields (unchanged) ----
    ambulance_available: bool = False
    ambulance_count: int = Field(default=0, ge=0)

    # ---- Existing location coordinates (unchanged) ----
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class HospitalCreate(HospitalBase):
    """
    Used on registration. Every NEW field is optional, so any existing
    frontend call that only sends the original fields still works.
    """
    pass


class HospitalResponse(HospitalBase):
    id: int
    approval_status: str
    rejection_reason: str | None = None
    submitted_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None

    # management_key is NEVER returned in the public response.
    # It is only shown to the NDMA admin when they approve the hospital.

    model_config = ConfigDict(from_attributes=True)


class HospitalAvailabilityUpdate(BaseModel):
    """
    Used by the hospital admin to update LIVE availability.
    Only live-state fields. Capacity fields (total_beds, icu_beds) are NOT
    editable here — those are structural and can only be changed via a
    fresh registration or NDMA admin action.
    """
    available_beds: int | None = Field(default=None, ge=0)
    available_icu_beds: int | None = Field(default=None, ge=0)
    ambulance_count: int | None = Field(default=None, ge=0)
    medical_staff: int | None = Field(default=None, ge=0)
    updated_by: str | None = None