from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.persistence.base import Base


class DoctorModel(Base):
    """Database representation of a doctor."""

    __tablename__ = "doctors"
    __table_args__ = (
        CheckConstraint(
            "consultation_price >= 0",
            name="ck_doctor_nonnegative_consultation_price",
        ),
        CheckConstraint(
            "currency = 'EUR'",
            name="ck_doctor_eur_currency",
        ),
        CheckConstraint(
            "rating_count >= 0",
            name="ck_doctor_nonnegative_rating_count",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(nullable=False, index=True)
    facility_id: Mapped[UUID] = mapped_column(nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    specialty: Mapped[str] = mapped_column(String(150), nullable=False)
    consultation_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    average_rating: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rating_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    availability_rules: Mapped[list[AvailabilityRuleModel]] = relationship(
        back_populates="doctor",
        cascade="all, delete-orphan",
    )
    schedule_versions: Mapped[list[ScheduleVersionModel]] = relationship(
        back_populates="doctor",
        cascade="all, delete-orphan",
    )
    absences: Mapped[list[AbsenceModel]] = relationship(
        back_populates="doctor",
        cascade="all, delete-orphan",
    )
    pending_changes: Mapped[list[PendingScheduleChangeModel]] = relationship(
        back_populates="doctor",
        cascade="all, delete-orphan",
    )


class ScheduleVersionModel(Base):
    """A complete recurring schedule effective from a given instant."""

    __tablename__ = "schedule_versions"
    __table_args__ = (
        UniqueConstraint(
            "doctor_id",
            "effective_from",
            name="uq_schedule_version_doctor_effective_from",
        ),
        Index(
            "ix_schedule_versions_doctor_effective_from",
            "doctor_id",
            "effective_from",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    doctor_id: Mapped[UUID] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
    )
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    doctor_timezone: Mapped[str] = mapped_column(String(64), nullable=False)

    doctor: Mapped[DoctorModel] = relationship(back_populates="schedule_versions")
    rules: Mapped[list[AvailabilityRuleModel]] = relationship(
        back_populates="schedule_version",
        cascade="all, delete-orphan",
    )


class PendingScheduleChangeModel(Base):
    """A proposed schedule awaiting conflict resolution and activation."""

    __tablename__ = "pending_schedule_changes"
    __table_args__ = (
        Index(
            "uq_pending_schedule_change_one_unactivated_per_doctor",
            "doctor_id",
            unique=True,
            postgresql_where=text("status <> 'ACTIVATED'"),
        ),
    )

    operation_id: Mapped[UUID] = mapped_column(primary_key=True)
    doctor_id: Mapped[UUID] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    doctor_timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")

    doctor: Mapped[DoctorModel] = relationship(back_populates="pending_changes")
    proposed_rules: Mapped[list[AvailabilityRuleModel]] = relationship(
        back_populates="pending_change",
        cascade="all, delete-orphan",
    )


class AvailabilityRuleModel(Base):
    """A recurring working-hours rule."""

    __tablename__ = "availability_rules"
    __table_args__ = (
        CheckConstraint(
            "end_time > start_time",
            name="ck_availability_rule_time_order",
        ),
        CheckConstraint(
            "slot_duration > 0",
            name="ck_availability_rule_positive_duration",
        ),
        CheckConstraint(
            "NOT (schedule_version_id IS NOT NULL "
            "AND pending_operation_id IS NOT NULL)",
            name="ck_availability_rule_single_schedule_context",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    doctor_id: Mapped[UUID] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    schedule_version_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("schedule_versions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    pending_operation_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "pending_schedule_changes.operation_id",
            ondelete="CASCADE",
        ),
        nullable=True,
        index=True,
    )
    day: Mapped[str] = mapped_column(String(9), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    slot_duration: Mapped[int] = mapped_column(Integer, nullable=False)

    doctor: Mapped[DoctorModel] = relationship(back_populates="availability_rules")
    schedule_version: Mapped[ScheduleVersionModel | None] = relationship(
        back_populates="rules"
    )
    pending_change: Mapped[PendingScheduleChangeModel | None] = relationship(
        back_populates="proposed_rules"
    )


class AbsenceModel(Base):
    """A doctor's unavailable period."""

    __tablename__ = "absences"
    __table_args__ = (
        CheckConstraint(
            "end_date > start_date",
            name="ck_absence_date_order",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    doctor_id: Mapped[UUID] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)

    doctor: Mapped[DoctorModel] = relationship(back_populates="absences")


class OutboxEventModel(Base):
    """An event awaiting reliable delivery to the message broker."""

    __tablename__ = "outbox_events"
    __table_args__ = (
        Index(
            "ix_outbox_events_status_created_at",
            "status",
            "created_at",
        ),
    )

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    event_version: Mapped[int] = mapped_column(Integer, nullable=False)
    aggregate_id: Mapped[UUID] = mapped_column(nullable=False)
    aggregate_version: Mapped[int] = mapped_column(Integer, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    correlation_id: Mapped[UUID] = mapped_column(nullable=False)
    producer: Mapped[str] = mapped_column(String(100), nullable=False)
    routing_key: Mapped[str] = mapped_column(String(150), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
