from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import DateTime, JSON, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class AvailabilityChangeOperationModel(Base):
    """Persistence model for idempotent availability-change operations."""

    __tablename__ = "availability_change_operations"

    operation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    doctor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    appointment_ids: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
    )

    cancellation_reason: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )

    cancelled_appointment_ids: Mapped[list[str] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    unchanged_appointments: Mapped[list[dict[str, str]] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )