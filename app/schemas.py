import re
from datetime import date, datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import VIOLATIONS


def normalize_vehicle(value: str) -> str:
    compact = "".join(char for char in value.upper() if char.isalnum())
    standard = re.fullmatch(r"([A-Z]{2})(\d{1,2})([A-Z]{1,3})(\d{4})", compact)
    bharat = re.fullmatch(r"(\d{2})BH(\d{4})([A-Z]{1,2})", compact)
    if standard:
        return "".join(standard.groups())
    if bharat:
        return "".join(bharat.groups()[:1]) + "BH" + "".join(bharat.groups()[1:])
    raise ValueError("Enter a valid registration number, such as MH12AB4582 or 22BH4581AA.")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class UserOut(BaseModel):
    id: str
    name: str
    username: str
    role: str


class ChallanCreate(BaseModel):
    vehicle_number: str = Field(min_length=1, max_length=20)
    violation_type: str
    fine_amount: int = Field(gt=0, le=50000)
    violation_date: datetime
    location: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=500)

    @field_validator("vehicle_number")
    @classmethod
    def validate_vehicle(cls, value: str) -> str:
        return normalize_vehicle(value)

    @field_validator("violation_type")
    @classmethod
    def validate_violation(cls, value: str) -> str:
        if value not in VIOLATIONS:
            raise ValueError("Select a supported violation type.")
        return value

    @field_validator("location")
    @classmethod
    def clean_location(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 3:
            raise ValueError("Location must contain at least 3 characters.")
        return value

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("violation_date")
    @classmethod
    def validate_violation_date(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value.year < 2000 or value > datetime.now(timezone.utc):
            raise ValueError("Violation date must be between 2000 and the current time.")
        return value


class ChallanUpdate(BaseModel):
    violation_type: str | None = None
    fine_amount: int | None = Field(default=None, gt=0, le=50000)
    violation_date: datetime | None = None
    location: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("violation_type")
    @classmethod
    def validate_violation(cls, value: str | None) -> str | None:
        if value is not None and value not in VIOLATIONS:
            raise ValueError("Select a supported violation type.")
        return value

    @field_validator("violation_date")
    @classmethod
    def validate_violation_date(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value.year < 2000 or value > datetime.now(timezone.utc):
            raise ValueError("Violation date must be between 2000 and the current time.")
        return value


class CancelRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Cancellation reason must contain at least 5 characters.")
        return value


class ChallanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    challan_number: str
    vehicle_number: str
    violation_type: str
    fine_amount: int
    violation_date: date
    location: str
    description: str
    payment_status: str
    clearance_status: str
    status: str
    inspector_id: str
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None
    cancellation_reason: str | None


class PublicChallanOut(BaseModel):
    challan_number: str
    violation_type: str
    fine_amount: int
    violation_date: date
    location: str
    payment_status: str
    clearance_status: str


class AuditOut(BaseModel):
    id: str
    actor: str | None
    action: str
    record_type: str
    record_id: str
    summary: str
    created_at: datetime


def challan_dict(challan) -> dict:
    return {
        "id": challan.id,
        "challan_number": challan.challan_number,
        "vehicle_number": challan.vehicle.registration_number,
        "violation_type": challan.violation_type,
        "fine_amount": challan.fine_amount_paise // 100,
        "violation_date": challan.violation_date,
        "location": challan.location,
        "description": challan.description,
        "payment_status": challan.payment_status,
        "clearance_status": challan.clearance_status,
        "status": challan.status,
        "inspector_id": challan.inspector_id,
        "created_at": challan.created_at,
        "updated_at": challan.updated_at,
        "cancelled_at": challan.cancelled_at,
        "cancellation_reason": challan.cancellation_reason,
    }
