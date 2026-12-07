"""Event contracts consumed by the Notification Service.

Mirror of the contracts in /shared (AppointmentEvent, DoctorAbsenceRecorded).
Field names are camelCase on the wire.
"""

import enum
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr
from pydantic.alias_generators import to_camel


class _Event(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class AppointmentEventType(str, enum.Enum):
    BOOKED = "BOOKED"
    RESCHEDULED = "RESCHEDULED"
    CANCELLED = "CANCELLED"
    AUTO_CANCELLED_LATE = "AUTO_CANCELLED_LATE"
    CANCELLED_DOCTOR_ABSENT = "CANCELLED_DOCTOR_ABSENT"
    CHECKED_IN = "CHECKED_IN"
    COMPLETED = "COMPLETED"


class AppointmentEvent(_Event):
    event_id: uuid.UUID
    event_type: AppointmentEventType
    occurred_at: datetime
    appointment_id: uuid.UUID
    patient_id: uuid.UUID
    patient_email: EmailStr | None = None
    patient_name: str | None = None
    doctor_id: uuid.UUID
    doctor_name: str | None = None
    start_time: datetime
    previous_start_time: datetime | None = None   # set for RESCHEDULED
    location: str | None = None


class DoctorAbsenceRecorded(_Event):
    event_id: uuid.UUID
    occurred_at: datetime
    doctor_id: uuid.UUID
    doctor_email: EmailStr | None = None
    doctor_name: str | None = None
    start: datetime
    end: datetime
    reason: str | None = None
