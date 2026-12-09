"""Event contracts consumed by notification-service.

The common envelope and the payloads of shared/events/event-catalog.md. Events carry identifiers
only: names and email addresses come from user-auth-service (app/contacts.py).
"""

import enum
import re
import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: uuid.UUID
    event_type: str
    event_version: int = 1
    aggregate_id: uuid.UUID
    aggregate_version: int
    occurred_at: datetime
    correlation_id: str | None = None
    producer: str | None = None
    payload: dict = {}


class AppointmentPayload(BaseModel):
    """Payload shared by every appointment.* event (clinic-local date and HH:MM times)."""

    model_config = ConfigDict(extra="ignore")

    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    facility_id: uuid.UUID | None = None
    resource_id: uuid.UUID | None = None
    appointment_date: date
    start_time: time
    end_time: time | None = None
    # appointment.rescheduled only
    previous_appointment_date: date | None = None
    previous_start_time: time | None = None
    previous_end_time: time | None = None
    # appointment.cancelled only
    cancellation_reason: str | None = None


class DoctorAbsencePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    absence_id: uuid.UUID
    doctor_id: uuid.UUID
    from_date: date
    to_date: date
    reason: str


class ReportCreatedPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    report_id: uuid.UUID
    appointment_id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID


class Kind(str, enum.Enum):
    """The events this service reacts to: the routing key without its dots."""

    BOOKED = "appointment.booked"
    RESCHEDULED = "appointment.rescheduled"
    CANCELLED = "appointment.cancelled"
    AUTO_CANCELLED_LATE = "appointment.auto_cancelled_late"
    CANCELLED_DOCTOR_ABSENT = "appointment.cancelled_doctor_absent"
    CHECKED_IN = "appointment.checked_in"
    COMPLETED = "appointment.completed"
    NO_SHOW = "appointment.no_show"
    EXPIRED = "appointment.expired"
    DOCTOR_ABSENCE_RECORDED = "doctor.absence_recorded"
    REPORT_CREATED = "report.created"

    @property
    def is_appointment(self) -> bool:
        return self.value.startswith("appointment.")


def event_kind(routing_key: str | None, event_type: str | None) -> Kind | None:
    """Uses the routing key (appointment.booked), or else the event type (AppointmentBooked).
    Returns None for an event this service does not know."""
    for candidate in (routing_key, _dotted(event_type)):
        if candidate:
            try:
                return Kind(candidate)
            except ValueError:
                continue
    return None


def _dotted(event_type: str | None) -> str | None:
    """AppointmentAutoCancelledLate -> appointment.auto_cancelled_late"""
    if not event_type or not (m := re.fullmatch(r"(Appointment|Doctor|Report)([A-Za-z]+)", event_type)):
        return None
    return f"{m.group(1).lower()}.{re.sub(r'(?<!^)(?=[A-Z])', '_', m.group(2)).lower()}"
