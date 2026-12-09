"""Entities from class diagram CD8 (Notification Service)."""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class NotificationType(str, enum.Enum):
    BOOKING_CONFIRMATION = "BOOKING_CONFIRMATION"
    APPOINTMENT_REMINDER = "APPOINTMENT_REMINDER"
    ABSENCE_ALERT = "ABSENCE_ALERT"
    CHANGE_ALERT = "CHANGE_ALERT"
    REPORT_AVAILABLE = "REPORT_AVAILABLE"


class Channel(str, enum.Enum):
    EMAIL = "EMAIL"
    IN_APP = "IN_APP"


class NotificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


class Notification(Base):
    __tablename__ = "notifications"

    # --- fields from CD8 ---
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    recipient_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    type: Mapped[NotificationType] = mapped_column(Enum(NotificationType, name="notification_type"))
    channel: Mapped[Channel] = mapped_column(Enum(Channel, name="channel"))
    content: Mapped[str] = mapped_column(Text)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[NotificationStatus] = mapped_column(
        Enum(NotificationStatus, name="notification_status"), default=NotificationStatus.PENDING
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0)

    # --- implementation fields (not in CD8) ---
    subject: Mapped[str] = mapped_column(String(255), default="")
    recipient_email: Mapped[str | None] = mapped_column(String(320), nullable=True)  # EMAIL channel only
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # IN_APP only
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_notifications_due", "status", "scheduled_at"),)


class ProcessedEvent(Base):
    """Idempotent consumer: remembers the eventIds already handled (at-least-once delivery)."""

    __tablename__ = "processed_events"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AggregateVersion(Base):
    """Last applied aggregate_version per aggregate (appointment, absence, report).

    An event whose version is not higher than this one is late or out of order and is ignored:
    for example a booking confirmation that arrives after the cancellation."""

    __tablename__ = "aggregate_versions"

    aggregate_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
