"""End-to-end with a real RabbitMQ and Redis (compose.test.yaml starts them).
Skipped when TEST_RABBITMQ_URL / TEST_REDIS_URL are not set, e.g. when running pytest on a laptop."""
import asyncio
import contextlib
import os
import uuid

import aio_pika
import pytest
from sqlalchemy import select

from app.config import settings
from app.consumer import AppointmentEventConsumer
from app.db import SessionLocal
from app.models import EntryStatus, QueueEntry
from app.realtime import Broadcaster
from tests.conftest import booked, event

RABBITMQ_URL = os.environ.get("TEST_RABBITMQ_URL")
REDIS_URL = os.environ.get("TEST_REDIS_URL")
EXCHANGE = "clinilink.events"
DLQ = "queue-resource-service.appointment-events.dlq"

needs_rabbitmq = pytest.mark.skipif(not RABBITMQ_URL, reason="TEST_RABBITMQ_URL not set")
needs_redis = pytest.mark.skipif(not REDIS_URL, reason="TEST_REDIS_URL not set")


async def eventually(check, timeout: float = 15.0):
    """Polls an async check until it returns something truthy."""
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        result = await check()
        if result:
            return result
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError("condition not met in time")
        await asyncio.sleep(0.2)


@pytest.fixture
async def running_consumer(monkeypatch):
    monkeypatch.setattr(settings, "rabbitmq_url", RABBITMQ_URL)
    c = AppointmentEventConsumer()
    task = asyncio.create_task(c.run())

    async def ready():
        return c.connected

    await eventually(ready, timeout=30)
    yield c
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


@pytest.fixture
async def channel():
    conn = await aio_pika.connect_robust(RABBITMQ_URL)
    async with conn:
        ch = await conn.channel()
        dlq = await ch.declare_queue(DLQ, passive=True)
        await dlq.purge()
        yield ch


async def publish(ch, msg: tuple[bytes, str]) -> None:
    body, routing_key = msg
    ex = await ch.get_exchange(EXCHANGE)
    await ex.publish(aio_pika.Message(body, content_type="application/json",
                                      delivery_mode=aio_pika.DeliveryMode.PERSISTENT), routing_key=routing_key)


async def statuses(appointment_id):
    async with SessionLocal() as s:
        return [e.status for e in (await s.execute(
            select(QueueEntry).where(QueueEntry.appointment_id == appointment_id))).scalars()]


@needs_rabbitmq
async def test_events_published_on_the_exchange_update_the_queue(running_consumer, channel):
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await publish(channel, booked(appt, 1, patient, doctor, "10:00"))
    assert await eventually(lambda: statuses(appt)) == [EntryStatus.WAITING]

    await publish(channel, event("cancelled", appt, 2))

    async def removed():
        return await statuses(appt) == [EntryStatus.REMOVED]

    await eventually(removed)


@needs_rabbitmq
async def test_malformed_message_ends_up_in_the_dead_letter_queue(running_consumer, channel):
    await publish(channel, (b"definitely not json", "appointment.booked"))
    dlq = await channel.declare_queue(DLQ, passive=True)

    async def dead_lettered():
        return await dlq.get(no_ack=True, fail=False)

    msg = await eventually(dead_lettered)
    assert msg.body == b"definitely not json"


@needs_redis
async def test_updates_reach_clients_of_another_instance_through_redis():
    """Two service instances: the change is processed on A, the screen is connected to B."""

    class Socket:
        def __init__(self):
            self.sent = []

        async def send_json(self, data):
            self.sent.append(data)

    a, b = Broadcaster(REDIS_URL), Broadcaster(REDIS_URL)
    await a.start()
    await b.start()
    try:
        assert await a.status() == "UP"
        screen = Socket()
        b.subscribe("DOCTOR:x:2026-11-10", screen)

        async def delivered():
            # B's listener may not be subscribed yet, so publish until it arrives
            await a.publish("DOCTOR:x:2026-11-10", {"waiting_count": 3})
            return screen.sent

        assert (await eventually(delivered))[0] == {"waiting_count": 3}
    finally:
        await a.stop()
        await b.stop()
