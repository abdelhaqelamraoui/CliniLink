import uuid
from datetime import UTC, date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ReportModel(Base):
    """One report per completed consultation, written by its doctor (FR11, FR17). The names
    are copies taken from appointment-service when the report is written."""

    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    appointment_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    doctor_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    patient_name: Mapped[str] = mapped_column(String(200), default="")
    doctor_name: Mapped[str] = mapped_column(String(200), default="")
    specialty: Mapped[str] = mapped_column(String(40), default="")
    facility_name: Mapped[str] = mapped_column(String(200), default="")
    visit_date: Mapped[date] = mapped_column(Date)
    diagnosis: Mapped[str] = mapped_column(Text)
    prescription: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    # Null: written before these fields existed, or not stated.
    follow_up_recommended: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    doctor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )


class CompletedVisitModel(Base):
    """Projection of appointment.completed: consultations that may get a report."""

    __tablename__ = "completed_visits"

    appointment_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    doctor_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    visit_date: Mapped[date] = mapped_column(Date)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ProcessedEventModel(Base):
    """Inbox: event ids already applied, so a redelivery changes nothing."""

    __tablename__ = "processed_events"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutboxModel(Base):
    """Events committed with the report; the relay publishes them afterwards."""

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
