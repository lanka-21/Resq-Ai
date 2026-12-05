from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class ShelterBase(BaseModel):
    # ---- Basic Information ----
    shelter_name: str = Field(..., min_length=2)
    shelter_type: str
    contact_number: str
    emergency_contact: str | None = None
    email: str | None = None
    address: str

    # ---- Location Breakdown ----
    state: str | None = None
    district: str | None = None
    city: str | None = None

    # ---- Shelter Administrator ----
    admin_name: str | None = None
    admin_phone: str | None = None
    admin_email: str | None = None

    # ---- Capacity ----
    total_capacity: int = Field(default=0, ge=0)
    available_capacity: int = Field(default=0, ge=0)
    total_rooms: int = Field(default=0, ge=0)
    available_rooms: int = Field(default=0, ge=0)

    # ---- Facilities Status ----
    food_status: str | None = "Available"
    water_status: str | None = "Available"
    sanitation_status: str | None = "Available"
    medical_aid: bool = False
    power_backup: bool = False

    # ---- Operational Status ----
    operational_status: str = "ACTIVE"  # ACTIVE | FULL | CLOSED

    # ---- Location Coordinates ----
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class ShelterCreate(ShelterBase):
    """Used when registering a new shelter."""
    pass


class ShelterResponse(ShelterBase):
    id: int
    approval_status: str
    rejection_reason: str | None = None
    submitted_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by: str | None = None

    # management_key is NEVER returned in public response.
    # Only shown to admin when they generate it.

    model_config = ConfigDict(from_attributes=True)


class ShelterAvailabilityUpdate(BaseModel):
    """
    Used by the shelter admin to update LIVE availability.
    Only operational fields. Capacity fields (total_capacity, total_rooms)
    are structural and can only be set at registration or by admin.
    """
    available_capacity: int | None = Field(default=None, ge=0)
    available_rooms: int | None = Field(default=None, ge=0)
    food_status: str | None = None
    water_status: str | None = None
    sanitation_status: str | None = None
    operational_status: str | None = None  # ACTIVE | FULL | CLOSED
    updated_by: str | None = None