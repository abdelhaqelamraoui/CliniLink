"""In-app notifications of the signed-in user.

Reached only through the API Gateway, which validates the access token and sets X-User-Id
(architecture diagram: "tokens are validated at the Gateway")."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import Channel, Notification, NotificationStatus, NotificationType

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient_id: uuid.UUID
    type: NotificationType
    channel: Channel
    content: str
    scheduled_at: datetime
    status: NotificationStatus
    retry_count: int


@router.get("", response_model=list[NotificationOut])
async def my_notifications(
    s: Annotated[AsyncSession, Depends(get_session)],
    user_id: Annotated[uuid.UUID | None, Header(alias="X-User-Id")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """The current user's in-app notifications that have been delivered, newest first."""
    if user_id is None:
        raise HTTPException(401, "not signed in")
    return (await s.scalars(
        select(Notification)
        .where(Notification.recipient_id == user_id,
               Notification.channel == Channel.IN_APP,
               Notification.status == NotificationStatus.SENT)
        .order_by(Notification.scheduled_at.desc())
        .limit(limit).offset(offset)
    )).all()
