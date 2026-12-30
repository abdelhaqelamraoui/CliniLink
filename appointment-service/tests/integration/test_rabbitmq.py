"""The outbox relay on RabbitMQ: an event that no queue receives is not sent."""

import asyncio
from uuid import uuid4

import aio_pika

from app.infrastructure.messaging import relay
from app.infrastructure.persistence.appointment_model import OutboxModel
from tests.infrastructure.test_relay import add_event, stored


def test_an_event_without_a_queue_is_kept_until_it_has_one(
    db, rabbitmq_url, monkeypatch
):
    lost = add_event(db, "appointment.unbound")
    sent = add_event(db, "appointment.booked")
    name = f"ms3-test-{uuid4().hex[:12]}"
    settings = type(
        "S",
        (),
        {
            "rabbitmq_url": rabbitmq_url,
            "events_exchange": name,
            "outbox_poll_seconds": 0.05,
        },
    )()

    async def until(published: bool) -> OutboxModel:
        async with asyncio.timeout(10):
            while True:
                row = stored(db, lost)
                if (row.published_at is not None) == published and row.attempts:
                    return row
                await asyncio.sleep(0.05)

    async def scenario():
        connection = await aio_pika.connect(rabbitmq_url)
        async with connection:
            channel = await connection.channel()
            exchange = await channel.declare_exchange(name, "topic")
            queue = await channel.declare_queue(name, exclusive=True)
            await queue.bind(exchange, "appointment.booked")
            running = asyncio.create_task(relay.run_relay(settings))
            try:
                row = await until(published=False)
                assert row.last_error == relay.NO_QUEUE
                first = await queue.get(timeout=5)
                assert first.message_id == str(sent)
                await first.ack()

                await queue.bind(exchange, "appointment.unbound")
                await until(published=True)
                second = await queue.get(timeout=5)
                assert second.message_id == str(lost)
                await second.ack()
            finally:
                running.cancel()
                await asyncio.gather(running, return_exceptions=True)
                await exchange.delete()

    asyncio.run(scenario())
    assert stored(db, sent).published_at is not None
