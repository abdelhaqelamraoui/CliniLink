"""Tables of the doctor database. Each service owns its database; nothing here is
shared.
"""

import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class FacilityModel(Base):
    __tablename__ = "facilities"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(16))  # CLINIC | HOSPITAL | LAB
    city: Mapped[str] = mapped_column(String(100), index=True)
    address: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class DoctorModel(Base):
    __tablename__ = "doctors"

    # The doctor's account id in user-auth-service (Keycloak sub): one id for the person
    # everywhere, so other services and events use it directly.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    specialty: Mapped[str] = mapped_column(String(32), index=True)
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("facilities.id"), index=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    currency: Mapped[str] = mapped_column(String(3), default="EUR")
    average_rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=Decimal("0"))
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    completed_visits: Mapped[int] = mapped_column(Integer, default=0)
    languages: Mapped[list[str]] = mapped_column(JSON, default=list)
    bio: Mapped[str] = mapped_column(Text, default="")
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class WorkingDayModel(Base):
    """One time range per weekday (1 = Monday ... 7 = Sunday)."""

    __tablename__ = "working_days"
    __table_args__ = (UniqueConstraint("doctor_id", "weekday"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"), index=True
    )
    weekday: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class AbsenceModel(Base):
    __tablename__ = "absences"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    doctor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"), index=True
    )
    from_date: Mapped[date] = mapped_column(Date)
    to_date: Mapped[date] = mapped_column(Date)  # inclusive
    reason: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class BookedSlotModel(Base):
    """This service's copy of the booked appointments, fed by appointment events.

    It may be a moment behind appointment-service, which stays the source of truth and
    prevents double booking itself."""

    __tablename__ = "booked_slots"

    appointment_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    doctor_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    slot_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    status: Mapped[str] = mapped_column(String(16))  # BOOKED | FREED | COMPLETED
    aggregate_version: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class RatingModel(Base):
    """Ratings already counted in a doctor's average (doctor.rated), so none is
    counted twice.
    """

    __tablename__ = "ratings"

    rating_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    doctor_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    appointment_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    score: Mapped[int] = mapped_column(Integer)


class ProcessedEventModel(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class OutboxModel(Base):
    """Events committed with the change they describe; the relay publishes them
    afterwards.
    """

    __tablename__ = "outbox"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    routing_key: Mapped[str] = mapped_column(String(64))
    envelope: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
