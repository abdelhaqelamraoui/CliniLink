"""The events this service consumes (shared/events/event-catalog.md). They carry identifiers
only: names and email addresses come from user-auth-service (app/contacts.py)."""

import enum
import uuid
from datetime import date, time

from pydantic import BaseModel, ConfigDict


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: uuid.UUID
    event_type: str
    aggregate_id: uuid.UUID  # the appointment id for appointment.* events
    payload: dict = {}


class AppointmentPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    appointment_date: date
    start_time: time
    # appointment.rescheduled only
    previous_appointment_date: date | None = None
    previous_start_time: time | None = None


class DoctorAbsencePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    doctor_id: uuid.UUID
    from_date: date
    to_date: date


class Kind(str, enum.Enum):
    """The routing keys this service reacts to. Other appointment.* events are ignored."""

    BOOKED = "appointment.booked"
    RESCHEDULED = "appointment.rescheduled"
    CANCELLED = "appointment.cancelled"
    AUTO_CANCELLED_LATE = "appointment.auto_cancelled_late"
    CANCELLED_DOCTOR_ABSENT = "appointment.cancelled_doctor_absent"
    DOCTOR_ABSENCE_RECORDED = "doctor.absence_recorded"
