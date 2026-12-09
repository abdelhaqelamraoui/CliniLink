"""Outbox relay: publishes committed outbox rows to clinilink.events, then marks them
published.

At-least-once: a crash between the publish and the update publishes the row again;
consumers deduplicate by event_id. Rows are claimed with FOR UPDATE SKIP LOCKED, so
several replicas can run the relay.
"""

import asyncio
import json
import logging
from datetime import UTC, datetime

import aio_pika
from sqlalchemy import select

from app.config import Settings
from app.infrastructure.persistence.appointment_model import OutboxModel
from app.infrastructure.persistence.database import SessionLocal

log = logging.getLogger(__name__)
BATCH = 50


async def publish_pending(exchange: aio_pika.abc.AbstractExchange) -> int:
    """Publish one batch. The rows stay locked until their outcome is written."""
    session = SessionLocal()
    try:
        rows = await asyncio.to_thread(
            lambda: session.scalars(
                select(OutboxModel)
                .where(OutboxModel.published_at.is_(None))
                .order_by(OutboxModel.created_at)
                .limit(BATCH)
                .with_for_update(skip_locked=True)
            ).all()
        )
        for row in rows:
            env = row.envelope
            try:
                await exchange.publish(
                    aio_pika.Message(
                        json.dumps(env).encode(),
                        content_type="application/json",
                        delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                        message_id=env["event_id"],
                        correlation_id=env.get("correlation_id"),
                        type=env["event_type"],
                    ),
                    routing_key=row.routing_key,
                )
            except Exception as e:  # broker down: keep the row for the next round
                row.attempts += 1
                row.last_error = str(e)[:1000]
                log.warning("publishing %s failed: %s", row.event_id, e)
                break
            row.published_at = datetime.now(UTC)
            row.attempts += 1
            log.info("published %s (%s)", env["event_type"], env["event_id"])
        await asyncio.to_thread(session.commit)
        return sum(1 for r in rows if r.published_at)
    finally:
        await asyncio.to_thread(session.close)


async def run_relay(settings: Settings) -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            async with connection:
                channel = await connection.channel(publisher_confirms=True)
                exchange = await channel.get_exchange(
                    settings.events_exchange, ensure=False
                )
                log.info("outbox relay publishing to %s", settings.events_exchange)
                while True:
                    published = await publish_pending(exchange)
                    if published < BATCH:
                        await asyncio.sleep(settings.outbox_poll_seconds)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("outbox relay stopped (%s), restarting in 5s", e)
            await asyncio.sleep(5)
