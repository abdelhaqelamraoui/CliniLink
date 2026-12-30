from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base

ACTIVE = "status IN ('CONFIRMED', 'CHECKED_IN')"


def utcnow() -> datetime:
    return datetime.now(UTC)


class AppointmentModel(Base):
    """SQLAlchemy model for storing appointments in PostgreSQL."""

    __tablename__ = "appointments"

    __table_args__ = (
        CheckConstraint("start_at < end_at", name="ck_appointments_valid_time_range"),
        CheckConstraint("price_amount >= 0", name="ck_appointments_valid_price"),
        # No double booking: one active appointment per doctor and start time. Two
        # simultaneous bookings of the same slot: the second insert fails.
        Index(
            "uq_appointments_active_slot",
            "doctor_id",
            "start_at",
            unique=True,
            postgresql_where=text(ACTIVE),
            sqlite_where=text(ACTIVE),
        ),
        # Nor two active appointments that overlap with different start times (a slot
        # length or working hours changed after a booking). PostgreSQL only.
        ExcludeConstraint(
            (text("doctor_id"), "="),
            (func.tstzrange(text("start_at"), text("end_at"), "[)"), "&&"),
            name="ex_appointments_active_overlap",
            using="gist",
            where=text(ACTIVE),
        ).ddl_if(dialect="postgresql"),
        UniqueConstraint(
            "patient_id", "idempotency_key", name="uq_appointments_idempotency"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    patient_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    doctor_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    facility_id: Mapped[UUID] = mapped_column(Uuid)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    price_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    price_currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(32), index=True)

    patient_name: Mapped[str] = mapped_column(String(200), default="")
    doctor_name: Mapped[str] = mapped_column(String(200), default="")
    specialty: Mapped[str] = mapped_column(String(32), default="")
    facility_name: Mapped[str] = mapped_column(String(160), default="")
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    checked_in_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cancelled_by: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    absence_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class OutboxModel(Base):
    """Events committed with the change they describe; the relay publishes them
    afterwards.
    """

    __tablename__ = "outbox"

    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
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


class ProcessedEventModel(Base):
    """Inbox: events already consumed (doctor.absence_recorded), so none is applied
    twice.
    """

    __tablename__ = "processed_events"

    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
