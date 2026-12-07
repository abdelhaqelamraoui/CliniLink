"""REST API (reached only through the API Gateway).

The gateway validates the JWT and forwards the caller's identity in the
X-User-Id and X-User-Roles headers (it must strip any client-supplied values).
"""

import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Channel, Notification, NotificationStatus, NotificationType

router = APIRouter(prefix="/notifications", tags=["notifications"])
admin = APIRouter(prefix="/admin/notifications", tags=["admin"])

Session = Annotated[AsyncSession, Depends(get_session)]


def current_user(x_user_id: Annotated[uuid.UUID | None, Header()] = None) -> uuid.UUID:
    if x_user_id is None:
        raise HTTPException(401, "missing X-User-Id (request must come through the API Gateway)")
    return x_user_id


def staff(x_user_roles: Annotated[str, Header()] = "") -> None:
    roles = {r.strip().upper() for r in x_user_roles.split(",")}
    if not roles & {"STAFF", "ADMIN", "SUPER_ADMIN"}:
        raise HTTPException(403, "staff only")


UserId = Annotated[uuid.UUID, Depends(current_user)]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient_id: uuid.UUID
    type: NotificationType
    channel: Channel
    subject: str
    content: str
    scheduled_at: datetime
    status: NotificationStatus
    retry_count: int
    sent_at: datetime | None
    read_at: datetime | None


@router.get("", response_model=list[NotificationOut])
async def my_notifications(s: Session, user: UserId, unread_only: bool = False,
                           limit: int = Query(50, le=200), offset: int = 0):
    """In-app notifications of the current user, newest first."""
    q = select(Notification).where(
        Notification.recipient_id == user,
        Notification.channel == Channel.IN_APP,
        Notification.status == NotificationStatus.SENT,
    )
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    q = q.order_by(Notification.sent_at.desc()).limit(limit).offset(offset)
    return (await s.scalars(q)).all()


@router.get("/unread-count")
async def unread_count(s: Session, user: UserId) -> dict:
    n = await s.scalar(select(func.count()).select_from(Notification).where(
        Notification.recipient_id == user,
        Notification.channel == Channel.IN_APP,
        Notification.status == NotificationStatus.SENT,
        Notification.read_at.is_(None),
    ))
    return {"unread": n}


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: uuid.UUID, s: Session, user: UserId):
    n = await s.get(Notification, notification_id)
    if n is None or n.recipient_id != user or n.channel != Channel.IN_APP:
        raise HTTPException(404, "notification not found")
    if n.read_at is None:
        n.read_at = datetime.now(timezone.utc)
        await s.commit()
    return n


@router.post("/read-all")
async def mark_all_read(s: Session, user: UserId) -> dict:
    rows = (await s.scalars(select(Notification).where(
        Notification.recipient_id == user, Notification.channel == Channel.IN_APP,
        Notification.status == NotificationStatus.SENT, Notification.read_at.is_(None),
    ))).all()
    now = datetime.now(timezone.utc)
    for n in rows:
        n.read_at = now
    await s.commit()
    return {"updated": len(rows)}


@admin.get("", response_model=list[NotificationOut], dependencies=[Depends(staff)])
async def list_all(s: Session, status: NotificationStatus | None = None,
                   recipient_id: uuid.UUID | None = None, limit: int = Query(100, le=500), offset: int = 0):
    """Back-office view, e.g. ?status=FAILED to see notifications that exhausted their retries."""
    q = select(Notification)
    if status:
        q = q.where(Notification.status == status)
    if recipient_id:
        q = q.where(Notification.recipient_id == recipient_id)
    q = q.order_by(Notification.created_at.desc()).limit(limit).offset(offset)
    return (await s.scalars(q)).all()
