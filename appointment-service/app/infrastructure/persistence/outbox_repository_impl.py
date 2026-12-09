
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.dto.outbox_event import OutboxEvent
from app.application.interfaces.outbox_repository import OutboxRepository
from app.infrastructure.persistence.outbox_event_model import (
    OutboxEventModel,
)


class SqlAlchemyOutboxRepository(OutboxRepository):
    """SQLAlchemy implementation of the transactional outbox."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, event: OutboxEvent) -> None:
        model = OutboxEventModel(
            event_id=event.event_id,
            event_type=event.event_type,
            event_version=event.event_version,
            aggregate_id=event.aggregate_id,
            aggregate_version=event.aggregate_version,
            occurred_at=event.occurred_at,
            correlation_id=event.correlation_id,
            producer=event.producer,
            payload=event.payload,
        )
        self.session.add(model)
        self.session.flush()

    def get_pending(self, limit: int = 50) -> list[OutboxEvent]:
        if limit <= 0:
            raise ValueError("Limit must be greater than zero")

        statement = (
            select(OutboxEventModel)
            .where(
                OutboxEventModel.published_at.is_(None),
                OutboxEventModel.dead_lettered_at.is_(None),
            )
            .order_by(
                OutboxEventModel.created_at.asc(),
                OutboxEventModel.event_id.asc(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )

        models = self.session.scalars(statement).all()

        return [
            OutboxEvent(
                event_id=model.event_id,
                event_type=model.event_type,
                event_version=model.event_version,
                aggregate_id=model.aggregate_id,
                aggregate_version=model.aggregate_version,
                occurred_at=model.occurred_at,
                correlation_id=model.correlation_id,
                producer=model.producer,
                payload=model.payload,
            )
            for model in models
        ]

    def get_attempts(self, event_id: UUID) -> int:
        model = self.session.get(OutboxEventModel, event_id)
        if model is None:
            raise LookupError(f"Outbox event {event_id} not found")
        return model.attempts

    def mark_published(self, event_id: UUID) -> None:
        model = self.session.get(OutboxEventModel, event_id)
        if model is None:
            raise LookupError(f"Outbox event {event_id} not found")

        model.published_at = datetime.now(timezone.utc)
        model.last_error = None
        self.session.flush()

    def record_failure(self, event_id: UUID, error: str) -> int:
        model = self.session.get(OutboxEventModel, event_id)
        if model is None:
            raise LookupError(f"Outbox event {event_id} not found")

        model.attempts += 1
        model.last_error = error[:4000]
        self.session.flush()
        return model.attempts

    def mark_dead_lettered(self, event_id: UUID) -> None:
        model = self.session.get(OutboxEventModel, event_id)
        if model is None:
            raise LookupError(f"Outbox event {event_id} not found")

        model.dead_lettered_at = datetime.now(timezone.utc)
        self.session.flush()
