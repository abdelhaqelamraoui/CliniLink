from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.domain.entities.appointment import Appointment


class AppointmentResponse(BaseModel):
    """camelCase, like the frontend's Appointment type (frontend/lib/api/types.ts)."""

    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, serialize_by_alias=True
    )

    id: UUID
    patient_id: UUID
    patient_name: str
    doctor_id: UUID
    doctor_name: str
    specialty: str
    facility_id: UUID
    facility_name: str
    start: datetime  # clinic-local, with offset
    end: datetime
    status: str
    price: float
    currency: str
    reason: str | None
    cancellation_reason: str | None
    checked_in_at: datetime | None
    version: int

    @classmethod
    def of(cls, a: Appointment, tz: ZoneInfo) -> AppointmentResponse:
        return cls(
            id=a.id,
            patient_id=a.patient_id,
            patient_name=a.patient_name,
            doctor_id=a.doctor_id,
            doctor_name=a.doctor_name,
            specialty=a.specialty,
            facility_id=a.facility_id,
            facility_name=a.facility_name,
            start=a.start_at.astimezone(tz),
            end=a.end_at.astimezone(tz),
            status=a.status.value,
            price=float(a.price.amount),
            currency=a.price.currency,
            reason=a.reason,
            cancellation_reason=a.cancellation_reason,
            checked_in_at=a.checked_in_at.astimezone(tz) if a.checked_in_at else None,
            version=a.version,
        )


class InternalAppointmentResponse(BaseModel):
    """For feedback-service and medical-records-service (snake_case, like the events):
    whether an appointment exists, whose it is and whether it took place."""

    id: UUID
    patient_id: UUID
    doctor_id: UUID
    facility_id: UUID
    status: str
    appointment_date: date
    start_time: str
    end_time: str
    # Names copied at booking, for readable records elsewhere (events carry no PII).
    patient_name: str
    doctor_name: str
    specialty: str
    facility_name: str

    @classmethod
    def of(cls, a: Appointment, tz: ZoneInfo) -> InternalAppointmentResponse:
        start, end = a.start_at.astimezone(tz), a.end_at.astimezone(tz)
        return cls(
            id=a.id,
            patient_id=a.patient_id,
            doctor_id=a.doctor_id,
            facility_id=a.facility_id,
            status=a.status.value,
            appointment_date=start.date(),
            start_time=start.strftime("%H:%M"),
            end_time=end.strftime("%H:%M"),
            patient_name=a.patient_name,
            doctor_name=a.doctor_name,
            specialty=a.specialty,
            facility_name=a.facility_name,
        )


class DailyStatsResponse(BaseModel):
    """Back-office figures of one day. `booked` excludes cancellations of any cause."""

    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, serialize_by_alias=True
    )

    day: date = Field(alias="date")
    booked: int
    cancelled: int
    by_status: dict[str, int]
