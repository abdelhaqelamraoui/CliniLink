"""Ratings (FR18): one per completed appointment, by its patient. The score goes out in
doctor.rated (doctor-availability-service keeps the average); the comment stays here."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.appointments import AppointmentClient
from app.auth import Viewer
from app.errors import ConflictError, ForbiddenError, NotFoundError
from app.models import OutboxModel, RatingModel

PRODUCER = "feedback-service"
DOCTOR_RATED = "doctor.rated"


def rated_envelope(rating: RatingModel, correlation_id: str | None) -> dict:
    event_id = uuid.uuid4()
    return {
        "event_id": str(event_id),
        "event_type": "DoctorRated",
        "event_version": 1,
        "aggregate_id": str(rating.id),
        "aggregate_version": 1,
        "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "correlation_id": correlation_id or str(event_id),
        "producer": PRODUCER,
        "payload": {
            "rating_id": str(rating.id),
            "doctor_id": str(rating.doctor_id),
            "appointment_id": str(rating.appointment_id),
            "score": rating.score,
        },
    }


def rate(
    db: Session,
    appointments: AppointmentClient,
    viewer: Viewer,
    appointment_id: uuid.UUID,
    score: int,
    comment: str | None,
    correlation_id: str | None = None,
) -> RatingModel:
    if not viewer.is_patient:
        raise ForbiddenError("Only patients can rate a visit.")
    if db.scalar(select(RatingModel).where(RatingModel.appointment_id == appointment_id)):
        raise ConflictError("ALREADY_RATED", "This visit has already been rated.")
    appt = appointments.get(appointment_id)
    if appt is None or appt.patient_id != viewer.user_id:
        # Somebody else's appointment looks the same as a missing one.
        raise NotFoundError("Appointment not found.")
    if appt.status != "COMPLETED":
        raise ConflictError("NOT_COMPLETED", "Only a completed visit can be rated.")
    rating = RatingModel(
        id=uuid.uuid4(),
        appointment_id=appointment_id,
        patient_id=viewer.user_id,
        doctor_id=appt.doctor_id,
        score=score,
        comment=(comment or "").strip() or None,
        visit_date=appt.appointment_date,
    )
    env = rated_envelope(rating, correlation_id)
    db.add(rating)
    db.add(OutboxModel(event_id=uuid.UUID(env["event_id"]), routing_key=DOCTOR_RATED, envelope=env))
    try:
        db.commit()
    except IntegrityError as e:  # two submissions at once: the unique index decides
        db.rollback()
        raise ConflictError("ALREADY_RATED", "This visit has already been rated.") from e
    return rating


def my_ratings(db: Session, viewer: Viewer) -> list[RatingModel]:
    return list(
        db.scalars(
            select(RatingModel)
            .where(RatingModel.patient_id == viewer.user_id)
            .order_by(RatingModel.created_at.desc())
        )
    )


def doctor_ratings(
    db: Session, doctor_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[RatingModel], int, float | None]:
    where = RatingModel.doctor_id == doctor_id
    count, avg = db.execute(select(func.count(), func.avg(RatingModel.score)).where(where)).one()
    rows = db.scalars(
        select(RatingModel)
        .where(where)
        .order_by(RatingModel.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(rows), int(count), (round(float(avg), 2) if avg is not None else None)
