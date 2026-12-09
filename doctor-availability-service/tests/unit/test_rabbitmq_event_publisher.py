import json
from types import SimpleNamespace

import pika
import pytest

from app.infrastructure.messaging.rabbitmq_event_publisher import (
    RabbitMQEventPublisher,
)


class FakeChannel:
    def __init__(self) -> None:
        self.exchange_declarations = []
        self.confirm_enabled = False
        self.published = []
        self.publish_result = True

    def exchange_declare(self, **kwargs) -> None:
        self.exchange_declarations.append(kwargs)

    def confirm_delivery(self) -> None:
        self.confirm_enabled = True

    def basic_publish(self, **kwargs):
        self.published.append(kwargs)
        return self.publish_result


class FakeConnection:
    def __init__(self, channel: FakeChannel) -> None:
        self.fake_channel = channel
        self.is_open = True
        self.closed = False

    def channel(self) -> FakeChannel:
        return self.fake_channel

    def close(self) -> None:
        self.closed = True
        self.is_open = False


def make_publisher(monkeypatch, channel):
    connection = FakeConnection(channel)

    monkeypatch.setattr(
        "app.infrastructure.messaging.rabbitmq_event_publisher.get_settings",
        lambda: SimpleNamespace(
            rabbitmq_url="amqp://guest:guest@localhost:5672/%2F",
            rabbitmq_exchange="clinilink.events",
        ),
    )
    monkeypatch.setattr(
        "app.infrastructure.messaging.rabbitmq_event_publisher.pika.URLParameters",
        lambda url: url,
    )
    monkeypatch.setattr(
        "app.infrastructure.messaging.rabbitmq_event_publisher.pika.BlockingConnection",
        lambda parameters: connection,
    )

    return RabbitMQEventPublisher(), connection


def test_publisher_declares_durable_topic_exchange_and_persistent_message(
    monkeypatch,
) -> None:
    channel = FakeChannel()
    publisher, connection = make_publisher(monkeypatch, channel)
    envelope = {
        "event_id": "event-123",
        "event_type": "DoctorAbsenceRecorded",
        "event_version": 1,
        "correlation_id": "correlation-123",
        "payload": {"doctor_id": "doctor-123"},
    }

    publisher.publish(envelope, "doctor.absence_recorded")

    assert channel.exchange_declarations == [
        {
            "exchange": "clinilink.events",
            "exchange_type": "topic",
            "durable": True,
        }
    ]
    assert channel.confirm_enabled is True
    assert len(channel.published) == 1

    message = channel.published[0]
    assert message["exchange"] == "clinilink.events"
    assert message["routing_key"] == "doctor.absence_recorded"
    assert message["mandatory"] is True
    assert json.loads(message["body"]) == envelope
    assert message["properties"].delivery_mode == 2
    assert message["properties"].content_type == "application/json"
    assert message["properties"].message_id == "event-123"
    assert message["properties"].correlation_id == "correlation-123"
    assert connection.closed is True


def test_publisher_raises_when_broker_does_not_confirm(monkeypatch) -> None:
    channel = FakeChannel()
    channel.publish_result = False
    publisher, connection = make_publisher(monkeypatch, channel)

    with pytest.raises(RuntimeError, match="did not confirm"):
        publisher.publish(
            {
                "event_id": "event-123",
                "correlation_id": "correlation-123",
            },
            "doctor.absence_recorded",
        )

    assert connection.closed is True


def test_publisher_reports_connection_failure(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.infrastructure.messaging.rabbitmq_event_publisher.get_settings",
        lambda: SimpleNamespace(
            rabbitmq_url="amqp://guest:guest@localhost:5672/%2F",
            rabbitmq_exchange="clinilink.events",
        ),
    )
    monkeypatch.setattr(
        "app.infrastructure.messaging.rabbitmq_event_publisher.pika.URLParameters",
        lambda url: url,
    )

    def fail_connection(parameters):
        raise pika.exceptions.AMQPConnectionError()

    monkeypatch.setattr(
        "app.infrastructure.messaging.rabbitmq_event_publisher.pika.BlockingConnection",
        fail_connection,
    )

    publisher = RabbitMQEventPublisher()

    with pytest.raises(RuntimeError, match="Failed to publish"):
        publisher.publish(
            {
                "event_id": "event-123",
                "correlation_id": "correlation-123",
            },
            "doctor.absence_recorded",
        )
