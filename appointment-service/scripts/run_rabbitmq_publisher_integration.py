import json
from datetime import datetime, timezone
from uuid import uuid4

import pika

from app.infrastructure.persistence.config import RABBITMQ_URL
from app.application.dto.outbox_event import OutboxEvent
from app.infrastructure.messaging.rabbitmq_publisher import RabbitMQPublisher


QUEUE_NAME = "appointment-events-test"


def main() -> None:
    event_id = uuid4()
    appointment_id = uuid4()
    now = datetime.now(timezone.utc)

    event = OutboxEvent(
        event_id=event_id,
        event_type="AppointmentBooked",
        event_version=1,
        aggregate_id=appointment_id,
        aggregate_version=1,
        occurred_at=now,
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

    publisher = RabbitMQPublisher(RABBITMQ_URL)
    consumer_connection = None

    try:
        # Publish through the actual application publisher.
        publisher.connect()
        publisher.publish(event)
        print(f"Published event: {event.event_id}")

        # Read the message from the real RabbitMQ test queue.
        parameters = pika.URLParameters(RABBITMQ_URL)
        consumer_connection = pika.BlockingConnection(parameters)
        channel = consumer_connection.channel()

        method, properties, body = channel.basic_get(
            queue=QUEUE_NAME,
            auto_ack=False,
        )

        if method is None:
            raise RuntimeError(
                f"No message received from queue {QUEUE_NAME}"
            )

        received = json.loads(body.decode("utf-8"))

        assert received["event_id"] == str(event_id)
        assert received["event_type"] == "AppointmentBooked"
        assert received["aggregate_id"] == str(appointment_id)
        assert received["producer"] == "appointment-service"
        assert received["payload"]["appointment_date"] == "2027-03-10"
        assert properties.content_type == "application/json"
        assert properties.delivery_mode == 2

        channel.basic_ack(delivery_tag=method.delivery_tag)

        print("Message received and validated successfully.")
        print(f"Event type: {received['event_type']}")
        print(f"Routing key: {method.routing_key}")
        print(f"Persistent delivery: {properties.delivery_mode == 2}")

    finally:
        if consumer_connection and consumer_connection.is_open:
            consumer_connection.close()
        publisher.close()


if __name__ == "__main__":
    main()
