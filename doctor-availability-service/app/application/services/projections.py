"""What this service does with the events it consumes.

- appointment.* keeps the copy of booked slots used by the free-slot list, and counts
  completed visits;
- doctor.rated folds the score into the doctor's average rating.

Each handler runs in the caller's transaction. Duplicates (event_id) and late or
out-of-order copies (aggregate_version) are ignored.
"""

import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.infrastructure.persistence.models import (
    BookedSlotModel,
    DoctorModel,
    ProcessedEventModel,
    RatingModel,
)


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
    model_config = ConfigDict(extra="ignore")

    doctor_id: uuid.UUID
    appointment_date: date
    start_time: time
    end_time: time


class RatingPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    rating_id: uuid.UUID
    doctor_id: uuid.UUID
    appointment_id: uuid.UUID
    score: int = Field(ge=1, le=5)


# routing key suffix -> status of the slot afterwards (None: no change)
APPOINTMENT_STATUS: dict[str, str | None] = {
    "booked": "BOOKED",
    "rescheduled": "BOOKED",
    "cancelled": "FREED",
    "auto_cancelled_late": "FREED",
    "cancelled_doctor_absent": "FREED",
    "no_show": "FREED",
    "expired": "FREED",
    "completed": "COMPLETED",
    "checked_in": None,
}


def _first_time(session: Session, event_id: uuid.UUID) -> bool:
    if session.get(ProcessedEventModel, event_id) is not None:
        return False
    session.add(ProcessedEventModel(event_id=event_id))
    return True


def apply_appointment_event(session: Session, action: str, env: EventEnvelope) -> bool:
    """Returns False when the event changed nothing (duplicate, older version or
    unknown action).
    """
    if action not in APPOINTMENT_STATUS or not _first_time(session, env.event_id):
        return False
    p = AppointmentPayload.model_validate(env.payload)
    slot = session.get(BookedSlotModel, env.aggregate_id)
    if slot is not None and slot.aggregate_version >= env.aggregate_version:
        return False
    status = APPOINTMENT_STATUS[action]
    previous = slot.status if slot is not None else None
    if slot is None:
        slot = BookedSlotModel(appointment_id=env.aggregate_id, status="BOOKED")
        session.add(slot)
    if status:
        slot.status = status
    if slot.status == "COMPLETED" and previous != "COMPLETED":
        _count_visit(session, p.doctor_id)
    slot.doctor_id = p.doctor_id
    slot.slot_date, slot.start_time, slot.end_time = (
        p.appointment_date,
        p.start_time,
        p.end_time,
    )
    slot.aggregate_version = env.aggregate_version
    slot.updated_at = datetime.now(UTC)
    return True


def _count_visit(session: Session, doctor_id: uuid.UUID) -> None:
    doctor = session.get(DoctorModel, doctor_id)
    if doctor is not None:
        doctor.completed_visits += 1


def apply_rating(session: Session, env: EventEnvelope) -> bool:
    if not _first_time(session, env.event_id):
        return False
    p = RatingPayload.model_validate(env.payload)
    if session.get(RatingModel, p.rating_id) is not None:
        return False
    session.add(
        RatingModel(
            rating_id=p.rating_id,
            doctor_id=p.doctor_id,
            appointment_id=p.appointment_id,
            score=p.score,
        )
    )
    doctor = session.get(DoctorModel, p.doctor_id)
    if doctor is not None:
        total = Decimal(doctor.average_rating) * doctor.rating_count + p.score
        doctor.rating_count += 1
        doctor.average_rating = (total / doctor.rating_count).quantize(Decimal("0.01"))
        doctor.version += 1
    return True
