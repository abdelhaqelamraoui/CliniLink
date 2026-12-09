import json
from datetime import datetime, timezone
from uuid import uuid4

import pika
from sqlalchemy import func, select

from app.application.dto.outbox_event import OutboxEvent
from app.infrastructure.messaging.outbox_dispatcher import OutboxDispatcher
from app.infrastructure.messaging.rabbitmq_publisher import RabbitMQPublisher
from app.infrastructure.persistence.config import RABBITMQ_URL
from app.infrastructure.persistence.database import SessionLocal
from app.infrastructure.persistence.outbox_event_model import OutboxEventModel
from app.infrastructure.persistence.outbox_repository_impl import (
    SqlAlchemyOutboxRepository,
)


DEAD_LETTER_QUEUE = "appointment-events-dlq-test"
MAX_ATTEMPTS = 3


def main() -> None:
    event_id = uuid4()
    publisher = RabbitMQPublisher(RABBITMQ_URL)
    consumer_connection = None
    database_event_created = False

    try:
        # Ensure the test will not dispatch unrelated events.
        session = SessionLocal()
        try:
            pending_count = session.scalar(
                select(func.count())
                .select_from(OutboxEventModel)
                .where(
                    OutboxEventModel.published_at.is_(None),
                    OutboxEventModel.dead_lettered_at.is_(None),
                )
            )

            if pending_count:
                raise RuntimeError(
                    f"Found {pending_count} pending outbox events. "
                    "Resolve them before running this test."
                )

            event = OutboxEvent(
                event_id=event_id,
                event_type="UnroutableTestEvent",
                event_version=1,
                aggregate_id=uuid4(),
                aggregate_version=1,
                occurred_at=datetime.now(timezone.utc),
                correlation_id=str(uuid4()),
                producer="appointment-service-integration-test",
                payload={"test": True},
            )

            SqlAlchemyOutboxRepository(session).add(event)
            session.commit()
            database_event_created = True

            print(f"Inserted test event: {event_id}")

        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        # Do not consume or overwrite messages already in the test DLQ.
        parameters = pika.URLParameters(RABBITMQ_URL)
        consumer_connection = pika.BlockingConnection(parameters)
        channel = consumer_connection.channel()

        queue_info = channel.queue_declare(
            queue=DEAD_LETTER_QUEUE,
            durable=True,
            passive=True,
        )

        if queue_info.method.message_count:
            raise RuntimeError(
                f"The dead-letter test queue already contains "
                f"{queue_info.method.message_count} messages. "
                "Inspect or clear it before this test."
            )

        # Each call represents one dispatcher cycle.
        publisher.connect()
        dispatcher = OutboxDispatcher(
            publisher,
            max_attempts=MAX_ATTEMPTS,
        )

        for attempt in range(1, MAX_ATTEMPTS + 1):
            published_count = dispatcher.dispatch_once()

            if published_count != 0:
                raise AssertionError(
                    "An unroutable event must not be marked as published."
                )

            print(f"Dispatcher cycle {attempt} completed.")

        # Verify the database state.
        session = SessionLocal()
        try:
            stored_event = session.get(OutboxEventModel, event_id)

            assert stored_event is not None
            assert stored_event.attempts == MAX_ATTEMPTS
            assert stored_event.published_at is None
            assert stored_event.dead_lettered_at is not None

            print(
                f"PostgreSQL recorded {stored_event.attempts} attempts "
                "and dead_lettered_at."
            )
        finally:
            session.close()

        # Verify the event reached the actual RabbitMQ DLQ.
        method, properties, body = channel.basic_get(
            queue=DEAD_LETTER_QUEUE,
            auto_ack=False,
        )

        if method is None:
            raise AssertionError("No message found in the dead-letter queue.")

        received = json.loads(body.decode("utf-8"))

        if received["event_id"] != str(event_id):
            channel.basic_nack(
                delivery_tag=method.delivery_tag,
                requeue=True,
            )
            raise AssertionError(
                "The dead-letter queue returned a different event."
            )

        assert received["event_type"] == "UnroutableTestEvent"
        assert method.routing_key == "unroutable.test.event"
        assert properties.headers["x-publish-attempts"] == MAX_ATTEMPTS

        channel.basic_ack(delivery_tag=method.delivery_tag)

        print("Dead-letter message received and acknowledged.")
        print(f"Dead-letter routing key: {method.routing_key}")
        print("Retry and dead-letter integration test passed.")

    finally:
        if consumer_connection and consumer_connection.is_open:
            consumer_connection.close()

        publisher.close()

        # Remove only this test's outbox row.
        if database_event_created:
            session = SessionLocal()
            try:
                test_event = session.get(OutboxEventModel, event_id)
                if test_event is not None:
                    session.delete(test_event)
                    session.commit()
                    print("Test outbox row cleaned up.")
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()


if __name__ == "__main__":
    main()
