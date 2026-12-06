"""
Pydantic schemas for AI-Featured Routing resource registration.
These endpoints save directly to the existing hospitals/shelters tables
with approval_status='APPROVED'.

Fields are identical to the existing HospitalCreate/ShelterCreate schemas,
but this file lives inside the ai_featured_routing module to keep it isolated.
"""

from pydantic import BaseModel, Field


# ============================================================
# HOSPITAL — Direct-approved registration
# ============================================================

class HospitalDirectCreate(BaseModel):
    # Required fields (matching existing HospitalCreate)
    hospital_name: str = Field(..., min_length=2)
    hospital_type: str
    contact_number: str
    address: str

    # Optional fields
    email: str | None = None
    state: str | None = None
    district: str | None = None
    city: str | None = None
    emergency_contact: str | None = None
    admin_name: str | None = None
    admin_phone: str | None = None
    admin_email: str | None = None

    total_beds: int = Field(default=0, ge=0)
    icu_beds: int = Field(default=0, ge=0)
    available_beds: int | None = Field(default=None, ge=0)
    available_icu_beds: int | None = Field(default=None, ge=0)
    medical_staff: int | None = Field(default=0, ge=0)

    facilities: str | None = None
    specialties: str | None = None
    emergency_services: str | None = None

    ambulance_available: bool = False
    ambulance_count: int = Field(default=0, ge=0)

    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


# ============================================================
# SHELTER — Direct-approved registration
# ============================================================

class ShelterDirectCreate(BaseModel):
    # Required fields (matching existing ShelterCreate)
    shelter_name: str = Field(..., min_length=2)
    shelter_type: str
    contact_number: str
    address: str

    # Optional fields
    emergency_contact: str | None = None
    email: str | None = None
    state: str | None = None
    district: str | None = None
    city: str | None = None
    admin_name: str | None = None
    admin_phone: str | None = None
    admin_email: str | None = None

    total_capacity: int = Field(default=0, ge=0)
    available_capacity: int = Field(default=0, ge=0)
    total_rooms: int = Field(default=0, ge=0)
    available_rooms: int = Field(default=0, ge=0)

    food_status: str | None = "Available"
    water_status: str | None = "Available"
    sanitation_status: str | None = "Available"
    medical_aid: bool = False
    power_backup: bool = False

    operational_status: str = "ACTIVE"

    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)