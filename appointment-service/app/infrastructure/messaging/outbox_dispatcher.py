
import logging

from app.infrastructure.messaging.rabbitmq_publisher import (
    RabbitMQPublisher,
)
from app.infrastructure.persistence.database import SessionLocal
from app.infrastructure.persistence.outbox_repository_impl import (
    SqlAlchemyOutboxRepository,
)


logger = logging.getLogger(__name__)

BATCH_SIZE = 50
MAX_ATTEMPTS = 3


class OutboxDispatcher:
    """Publish pending events and move exhausted events to the DLX."""

    def __init__(
        self,
        publisher: RabbitMQPublisher,
        batch_size: int = BATCH_SIZE,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("Batch size must be greater than zero")

        if max_attempts <= 0:
            raise ValueError("Maximum attempts must be greater than zero")

        self.publisher = publisher
        self.batch_size = batch_size
        self.max_attempts = max_attempts

    def _get_pending_events(self):
        session = SessionLocal()
        try:
            repository = SqlAlchemyOutboxRepository(session)
            events = repository.get_pending(self.batch_size)

            # This worker is designed for one dispatcher process.
            # Release database locks before performing network operations.
            session.commit()
            return events
        except Exception:
            session.rollback()
            logger.exception("Could not retrieve pending outbox events.")
            raise
        finally:
            session.close()

    @staticmethod
    def _get_attempts(event_id) -> int:
        session = SessionLocal()
        try:
            repository = SqlAlchemyOutboxRepository(session)
            attempts = repository.get_attempts(event_id)
            session.commit()
            return attempts
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @staticmethod
    def _record_failure(event_id, error: str) -> int:
        session = SessionLocal()
        try:
            repository = SqlAlchemyOutboxRepository(session)
            attempts = repository.record_failure(event_id, error)
            session.commit()
            return attempts
        except Exception:
            session.rollback()
            logger.exception(
                "Could not record failure for event %s",
                event_id,
            )
            raise
        finally:
            session.close()

    def _mark_published(self, event_id) -> None:
        session = SessionLocal()
        try:
            repository = SqlAlchemyOutboxRepository(session)
            repository.mark_published(event_id)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def _send_to_dead_letter(
        self,
        event,
        attempts: int,
        error: str,
    ) -> None:
        # Mark the database row only after RabbitMQ confirms publication.
        self.publisher.publish_dead_letter(
            event,
            attempts,
            error,
        )

        session = SessionLocal()
        try:
            repository = SqlAlchemyOutboxRepository(session)
            repository.mark_dead_lettered(event.event_id)
            session.commit()
        except Exception:
            session.rollback()
            logger.exception(
                "Could not mark event %s as dead-lettered",
                event.event_id,
            )
            raise
        finally:
            session.close()

    def _dispatch_event(self, event) -> bool:
        attempts = self._get_attempts(event.event_id)

        # A previous dead-letter attempt may have failed.
        # Retry the DLX publication directly, not the main exchange.
        if attempts >= self.max_attempts:
            self._send_to_dead_letter(
                event,
                attempts,
                "Maximum publication attempts reached",
            )
            return False

        try:
            self.publisher.publish(event)
            self._mark_published(event.event_id)
            return True

        except Exception as exc:
            logger.exception(
                "Failed to publish outbox event %s",
                event.event_id,
            )

            attempts = self._record_failure(
                event.event_id,
                str(exc),
            )

            if attempts >= self.max_attempts:
                self._send_to_dead_letter(
                    event,
                    attempts,
                    str(exc),
                )

            return False

    def dispatch_once(self) -> int:
        """Publish one batch and return the number successfully published."""
        pending_events = self._get_pending_events()
        published_count = 0

        for event in pending_events:
            try:
                if self._dispatch_event(event):
                    published_count += 1
            except Exception:
                # Keep this event pending so the next worker iteration
                # can retry its publication or dead-letter operation.
                logger.exception(
                    "Dispatch processing failed for event %s",
                    event.event_id,
                )

        return published_count
