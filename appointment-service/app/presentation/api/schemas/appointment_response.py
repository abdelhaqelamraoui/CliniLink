
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.domain.enums.appointment_status import AppointmentStatus


class MoneyResponse(BaseModel):
    """HTTP representation of a monetary value."""

    model_config = ConfigDict(
        from_attributes=True,
        frozen=True,
    )

    amount: Decimal
    currency: str


class AppointmentResponse(BaseModel):
    """HTTP representation of an appointment."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID

    start_at: datetime
    end_at: datetime

    price: MoneyResponse | None

    status: AppointmentStatus
    checked_in_at: datetime | None
    cancellation_reason: str | None
    cancelled_by: UUID | None

    version: int
