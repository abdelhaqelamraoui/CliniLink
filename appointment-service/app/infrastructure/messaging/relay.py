"""Outbox relay: publishes committed outbox rows to clinilink.events, then marks them
published.

At-least-once: a crash between the publish and the update publishes the row again;
consumers deduplicate by event_id. Rows are claimed with FOR UPDATE SKIP LOCKED, so
several replicas can run the relay.

An event that no queue received (a missing binding) is returned by the broker: it stays
unpublished and is retried, without holding back the others.
"""

import asyncio
import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

import aio_pika
from aio_pika.exceptions import PublishError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.infrastructure.persistence.appointment_model import OutboxModel
from app.infrastructure.persistence.database import SessionLocal

log = logging.getLogger(__name__)
BATCH = 50
NO_QUEUE = "returned by the broker: no queue is bound to this routing key"


def _claim(session: Session, returned: set[UUID]) -> Sequence[OutboxModel]:
    """The oldest unpublished rows, without those the broker just returned."""
    return session.scalars(
        select(OutboxModel)
        .where(
            OutboxModel.published_at.is_(None), OutboxModel.event_id.not_in(returned)
        )
        .order_by(OutboxModel.created_at)
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    ).all()


async def _publish(
    exchange: aio_pika.abc.AbstractExchange,
    rows: Sequence[OutboxModel],
    returned: set[UUID],
) -> int:
    """Publish the rows in order and write their outcome. Returned events are added to
    ``returned``; any other failure ends the round."""
    published = 0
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
                mandatory=True,
            )
        except PublishError:
            if row.last_error != NO_QUEUE:  # once, not at every retry
                log.error("%s (%s) %s", row.routing_key, row.event_id, NO_QUEUE)
            row.attempts += 1
            row.last_error = NO_QUEUE
            returned.add(row.event_id)
            continue
        except Exception as e:  # broker down: keep the row for the next round
            row.attempts += 1
            row.last_error = str(e)[:1000]
            log.warning("publishing %s failed: %s", row.event_id, e)
            break
        row.published_at = datetime.now(UTC)
        row.attempts += 1
        published += 1
        log.info("published %s (%s)", env["event_type"], env["event_id"])
    return published


async def publish_pending(exchange: aio_pika.abc.AbstractExchange) -> int:
    """Publish one batch. The rows stay locked until their outcome is written.

    The channel must be opened with on_return_raises, or returned events are lost."""
    session = SessionLocal()
    returned: set[UUID] = set()
    try:
        while True:
            rows = await asyncio.to_thread(_claim, session, returned)
            published = await _publish(exchange, rows, returned)
            if (
                published
                or not rows
                or not returned.issuperset(row.event_id for row in rows)
            ):
                break
            # Nothing but returned events: look behind them.
        await asyncio.to_thread(session.commit)
        return published
    finally:
        await asyncio.to_thread(session.close)


async def run_relay(settings: Settings) -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            async with connection:
                channel = await connection.channel(
                    publisher_confirms=True, on_return_raises=True
                )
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
