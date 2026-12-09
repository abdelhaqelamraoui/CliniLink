
import json
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import MagicMock

import pytest

from app.application.dto.outbox_event import OutboxEvent
from app.infrastructure.messaging.rabbitmq_publisher import (
    DEAD_LETTER_EXCHANGE_NAME,
    EXCHANGE_NAME,
    RabbitMQPublisher,
)


@pytest.fixture
def event():
    return OutboxEvent(
        event_id=uuid4(),
        event_type="AppointmentBooked",
        event_version=1,
        aggregate_id=uuid4(),
        aggregate_version=1,
        occurred_at=datetime.now(timezone.utc),
        correlation_id="correlation-123",
        producer="appointment-service",
        payload={"patient_id": "patient-1"},
    )


@pytest.fixture
def publisher():
    instance = RabbitMQPublisher(
        "amqp://guest:guest@localhost:5672/%2F"
    )
    channel = MagicMock()
    channel.is_open = True
    channel.basic_publish.return_value = True
    instance.channel = channel
    return instance


def test_publisher_rejects_empty_url():
    with pytest.raises(ValueError, match="must not be empty"):
        RabbitMQPublisher("")


def test_routing_key_converts_event_type():
    assert (
        RabbitMQPublisher._routing_key("AppointmentBooked")
        == "appointment.booked"
    )


def test_routing_key_rejects_empty_event_type():
    with pytest.raises(ValueError, match="must not be empty"):
        RabbitMQPublisher._routing_key("")


def test_serialization_contains_event_envelope(event):
    serialized = RabbitMQPublisher._serialize_event(event)
    envelope = json.loads(serialized.decode("utf-8"))

    assert envelope["event_id"] == str(event.event_id)
    assert envelope["event_type"] == "AppointmentBooked"
    assert envelope["event_version"] == 1
    assert envelope["aggregate_id"] == str(event.aggregate_id)
    assert envelope["aggregate_version"] == 1
    assert envelope["correlation_id"] == "correlation-123"
    assert envelope["producer"] == "appointment-service"
    assert envelope["payload"] == {"patient_id": "patient-1"}


def test_publish_uses_main_exchange_and_persistent_message(
    event,
    publisher,
):
    publisher.publish(event)

    publisher.channel.basic_publish.assert_called_once()

    call = publisher.channel.basic_publish.call_args.kwargs

    assert call["exchange"] == EXCHANGE_NAME
    assert call["routing_key"] == "appointment.booked"
    assert call["mandatory"] is True
    assert call["properties"].delivery_mode == 2
    assert call["properties"].message_id == str(event.event_id)
    assert call["properties"].content_type == "application/json"


def test_publish_dead_letter_uses_dlx_and_error_headers(
    event,
    publisher,
):
    publisher.publish_dead_letter(
        event,
        attempts=3,
        error="Broker unavailable",
    )

    publisher.channel.basic_publish.assert_called_once()

    call = publisher.channel.basic_publish.call_args.kwargs

    assert call["exchange"] == DEAD_LETTER_EXCHANGE_NAME
    assert call["routing_key"] == "appointment.booked"
    assert call["mandatory"] is True
    assert call["properties"].headers == {
        "x-publish-attempts": 3,
        "x-last-error": "Broker unavailable",
    }


def test_unconfirmed_publication_raises_error(
    event,
    publisher,
):
    publisher.channel.basic_publish.return_value = False

    with pytest.raises(RuntimeError, match="did not confirm"):
        publisher.publish(event)
