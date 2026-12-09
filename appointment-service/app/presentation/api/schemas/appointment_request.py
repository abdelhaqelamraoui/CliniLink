
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator


class AppointmentRequestBase(BaseModel):
    """Common validation for appointment request schemas."""

    model_config = ConfigDict(extra="forbid")

    @field_validator("start_at", "end_at", check_fields=False)
    @classmethod
    def validate_timezone_aware(
        cls,
        value: datetime,
    ) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Datetime values must include timezone information")

        return value


class CreateAppointmentAPIRequest(AppointmentRequestBase):
    """HTTP request body for creating an appointment."""

    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID
    start_at: datetime
    end_at: datetime


class CancelAppointmentAPIRequest(BaseModel):
    """HTTP request body for cancelling an appointment."""

    model_config = ConfigDict(extra="forbid")

    cancellation_reason: str
    cancelled_by: UUID

    @field_validator("cancellation_reason")
    @classmethod
    def validate_cancellation_reason(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("A cancellation reason is required")

        return value


class RescheduleAppointmentAPIRequest(AppointmentRequestBase):
    """HTTP request body for rescheduling an appointment."""

    new_start_at: datetime
    new_end_at: datetime

    @field_validator(
        "new_start_at",
        "new_end_at",
    )
    @classmethod
    def validate_timezone_aware(
        cls,
        value: datetime,
    ) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Datetime values must include timezone information")

        return value
