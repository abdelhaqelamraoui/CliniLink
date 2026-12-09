import logging
from collections.abc import Callable
from datetime import UTC, datetime
from threading import Event

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.ports.event_publisher import EventPublisher
from app.infrastructure.persistence.models import OutboxEventModel

logger = logging.getLogger(__name__)


class OutboxWorker:
    """Publish pending outbox events and retain failed events for retry."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        publisher: EventPublisher,
        batch_size: int = 50,
        poll_interval: float = 5.0,
    ) -> None:
        if batch_size < 1:
            raise ValueError("batch_size must be positive.")
        if poll_interval <= 0:
            raise ValueError("poll_interval must be positive.")

        self.session_factory = session_factory
        self.publisher = publisher
        self.batch_size = batch_size
        self.poll_interval = poll_interval

    def publish_pending(self) -> int:
        """Publish a batch of pending events and return the success count."""
        published_count = 0

        with self.session_factory() as session:
            statement = (
                select(OutboxEventModel)
                .where(OutboxEventModel.status == "PENDING")
                .order_by(
                    OutboxEventModel.created_at,
                    OutboxEventModel.event_id,
                )
                .limit(self.batch_size)
                .with_for_update(skip_locked=True)
            )

            events = session.scalars(statement).all()

            for event in events:
                envelope = {
                    "event_id": str(event.event_id),
                    "event_type": event.event_type,
                    "event_version": event.event_version,
                    "aggregate_id": str(event.aggregate_id),
                    "aggregate_version": event.aggregate_version,
                    "occurred_at": event.occurred_at.isoformat(),
                    "correlation_id": str(event.correlation_id),
                    "producer": event.producer,
                    "payload": event.payload,
                }

                try:
                    self.publisher.publish(envelope, event.routing_key)
                    event.status = "PUBLISHED"
                    event.published_at = datetime.now(UTC)
                    event.last_error = None
                    published_count += 1
                except Exception as exc:
                    event.attempts += 1
                    event.last_error = str(exc)[:1000]
                    logger.warning(
                        "Failed to publish outbox event %s; attempt %s: %s",
                        event.event_id,
                        event.attempts,
                        exc,
                    )

            session.commit()

        return published_count

    def run_forever(self, stop_event: Event) -> None:
        """Continuously poll the outbox until the stop event is set."""
        while not stop_event.is_set():
            try:
                self.publish_pending()
            except Exception:
                logger.exception("Outbox worker iteration failed.")

            stop_event.wait(self.poll_interval)
