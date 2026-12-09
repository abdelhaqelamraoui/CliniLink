from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import DateTime, JSON, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.persistence.base import Base


class AvailabilityRequestModel(Base):
    """Persisted affected-period availability-change request."""

    __tablename__ = "availability_requests"

    operation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    doctor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )

    affected_periods: Mapped[list[dict[str, str]]] = mapped_column(
        JSON,
        nullable=False,
    )

    result: Mapped[dict[str, object] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )