"""Writes events to the outbox table in the caller's transaction (publish after
commit).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.infrastructure.persistence.models import OutboxModel

PRODUCER = "doctor-availability-service"


def record_event(
    session: Session,
    *,
    routing_key: str,
    event_type: str,
    aggregate_id: uuid.UUID,
    aggregate_version: int,
    payload: dict,
    correlation_id: str | None,
) -> uuid.UUID:
    event_id = uuid.uuid4()
    session.add(
        OutboxModel(
            event_id=event_id,
            routing_key=routing_key,
            envelope={
                "event_id": str(event_id),
                "event_type": event_type,
                "event_version": 1,
                "aggregate_id": str(aggregate_id),
                "aggregate_version": aggregate_version,
                "occurred_at": datetime.now(UTC).isoformat(),
                "correlation_id": correlation_id or str(event_id),
                "producer": PRODUCER,
                "payload": payload,
            },
        )
    )
    return event_id
