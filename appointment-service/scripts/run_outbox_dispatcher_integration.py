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


QUEUE_NAME = "appointment-events-test"


def main() -> None:
    event_id = uuid4()
    appointment_id = uuid4()

    publisher = RabbitMQPublisher(RABBITMQ_URL)
    consumer_connection = None
    database_event_created = False
    message_acknowledged = False

    try:
        # Do not let this integration test dispatch unrelated events.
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
                    f"There are already {pending_count} pending outbox "
                    "events. Stop the dispatcher and resolve these first."
                )

            event = OutboxEvent(
                event_id=event_id,
                event_type="AppointmentBooked",
                event_version=1,
                aggregate_id=appointment_id,
                aggregate_version=1,
                occurred_at=datetime.now(timezone.utc),
                correlation_id=str(uuid4()),
                producer="appointment-service",
                payload={
                    "patient_id": str(uuid4()),
                    "doctor_id": str(uuid4()),
                    "appointment_date": "2027-03-10",
                    "start_time": "10:00",
                    "end_time": "10:30",
                },
            )

            repository = SqlAlchemyOutboxRepository(session)
            repository.add(event)
            session.commit()
            database_event_created = True

            print(f"Inserted outbox event: {event_id}")

        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        # Dispatch the event using the real dispatcher and publisher.
        publisher.connect()
        dispatcher = OutboxDispatcher(publisher)

        published_count = dispatcher.dispatch_once()

        if published_count != 1:
            raise AssertionError(
                f"Expected 1 published event, got {published_count}"
            )

        print("Dispatcher published one event.")

        # Read the event from the real RabbitMQ queue.
        parameters = pika.URLParameters(RABBITMQ_URL)
        consumer_connection = pika.BlockingConnection(parameters)
        channel = consumer_connection.channel()

        method, properties, body = channel.basic_get(
            queue=QUEUE_NAME,
            auto_ack=False,
        )

        if method is None:
            raise AssertionError("No message received from RabbitMQ.")

        received = json.loads(body.decode("utf-8"))

        if received["event_id"] != str(event_id):
            channel.basic_nack(
                delivery_tag=method.delivery_tag,
                requeue=True,
            )
            raise AssertionError(
                "The received message was not the integration test event."
            )

        assert received["event_type"] == "AppointmentBooked"
        assert received["aggregate_id"] == str(appointment_id)
        assert received["producer"] == "appointment-service"
        assert properties.content_type == "application/json"
        assert properties.delivery_mode == 2

        # Verify the event was marked as published in PostgreSQL.
        session = SessionLocal()
        try:
            stored_event = session.get(OutboxEventModel, event_id)

            assert stored_event is not None
            assert stored_event.published_at is not None
            assert stored_event.dead_lettered_at is None
            assert stored_event.attempts == 0

            print("PostgreSQL published_at was recorded.")
        finally:
            session.close()

        channel.basic_ack(delivery_tag=method.delivery_tag)
        message_acknowledged = True

        print("RabbitMQ message acknowledged.")
        print("Full outbox-to-RabbitMQ integration test passed.")

    finally:
        if consumer_connection and consumer_connection.is_open:
            consumer_connection.close()

        publisher.close()

        # Remove only this test's database row.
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
