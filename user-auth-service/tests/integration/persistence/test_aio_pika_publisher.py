"""AioPikaPublisher against a real RabbitMQ (set TEST_RABBITMQ_URL, e.g. the dev broker).

Checks the broker side of docs/messaging/reliability.md 3.2-3.3: a confirmed publish
succeeds, and a message returned as unroutable raises, so the relay never marks it sent.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from src.infrastructure.messaging.relay import AioPikaPublisher, OutboundMessage

pytestmark = pytest.mark.integration

aio_pika = pytest.importorskip("aio_pika")
RABBITMQ_URL = os.environ.get("TEST_RABBITMQ_URL")
if not RABBITMQ_URL:
    pytest.skip("TEST_RABBITMQ_URL is not set", allow_module_level=True)

EXCHANGE = "clinilink.events"


def message(routing_key: str) -> OutboundMessage:
    event_id = uuid4()
    return OutboundMessage(
        message_id=event_id,
        exchange=EXCHANGE,
        routing_key=routing_key,
        payload={"event_id": str(event_id)},
        headers={"X-Correlation-ID": "corr-publisher-test"},
        occurred_at=datetime.now(UTC),
        event_version=1,
        correlation_id="corr-publisher-test",
        event_type="UserRegistered",
    )


async def test_an_unroutable_message_raises() -> None:
    publisher = AioPikaPublisher(RABBITMQ_URL)
    try:
        # No queue is bound to this key, so the broker returns the mandatory message.
        with pytest.raises(aio_pika.exceptions.PublishError):
            await publisher.publish(message(f"user.test_unroutable_{uuid4().hex}"))
    finally:
        await publisher.close()


async def test_a_routed_message_is_confirmed_with_its_properties() -> None:
    routing_key = f"user.test_routed_{uuid4().hex}"
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    publisher = AioPikaPublisher(RABBITMQ_URL)
    try:
        channel = await connection.channel()
        exchange = await channel.get_exchange(EXCHANGE, ensure=False)
        queue = await channel.declare_queue("", exclusive=True, auto_delete=True)
        await queue.bind(exchange, routing_key=routing_key)

        sent = message(routing_key)
        await publisher.publish(sent)

        received = await queue.get(timeout=5)
        await received.ack()
        assert received.message_id == str(sent.message_id)
        assert received.correlation_id == "corr-publisher-test"
        assert received.type == "UserRegistered"
        assert received.content_type == "application/json"
        assert received.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    finally:
        await publisher.close()
        await connection.close()
