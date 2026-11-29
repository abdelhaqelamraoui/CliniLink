from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.events import DomainEvent, StaffAssigned, StaffUnassigned
from src.infrastructure.persistence.models import OutboxEventModel

_STAFF_EVENTS = (StaffAssigned, StaffUnassigned)
_EVENT_VERSION = 1


def _aggregate_type(event: DomainEvent) -> str:
    return "staff_assignment" if isinstance(event, _STAFF_EVENTS) else "user"


class SqlAlchemyOutboxWriter:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, events: Sequence[DomainEvent], *, correlation_id: str | None) -> None:
        if not events:
            return
        rows: list[dict[str, Any]] = [
            {
                "id": event.event_id,
                "aggregate_type": _aggregate_type(event),
                "aggregate_id": event.aggregate_id,
                "aggregate_version": event.aggregate_version,
                "event_type": event.event_type,
                "event_version": _EVENT_VERSION,
                "payload": event.payload(),
                "correlation_id": correlation_id,
                "occurred_at": event.occurred_at,
            }
            for event in events
        ]
        await self._session.execute(insert(OutboxEventModel), rows)
        await self._session.flush()
