"""Consumes the two queues of this service (declared in
message-broker/definitions.json): doctor-availability-service.appointment-events
(appointment.*) and doctor-availability-service.doctor-rated (doctor.rated).

Ack only after the commit; malformed messages go straight to the dead-letter queue;
transient failures are requeued and dead-lettered by RabbitMQ after 3 deliveries
(x-delivery-limit).
"""

import asyncio
import enum
import logging

import aio_pika
from pydantic import ValidationError

from app.application.services.projections import (
    EventEnvelope,
    apply_appointment_event,
    apply_rating,
)
from app.config import Settings
from app.infrastructure.persistence.database import SessionLocal

log = logging.getLogger(__name__)


class Outcome(enum.StrEnum):
    ACK = "ack"
    IGNORED = "ignored"
    REJECT = "reject"
    RETRY = "retry"


def process(body: bytes, routing_key: str | None) -> Outcome:
    """Synchronous: run it in a worker thread."""
    try:
        env = EventEnvelope.model_validate_json(body)
    except ValidationError as e:
        log.error("rejecting invalid envelope (%s): %s", routing_key, e)
        return Outcome.REJECT
    key = routing_key or ""
    session = SessionLocal()
    try:
        if key.startswith("appointment."):
            changed = apply_appointment_event(
                session, key.removeprefix("appointment."), env
            )
        elif key == "doctor.rated":
            changed = apply_rating(session, env)
        else:
            log.info("ignoring %s (%s)", routing_key, env.event_id)
            return Outcome.IGNORED
        session.commit()
    except ValidationError as e:
        session.rollback()
        log.error(
            "rejecting %s (%s), invalid payload: %s", env.event_type, env.event_id, e
        )
        return Outcome.REJECT
    except Exception:
        session.rollback()
        log.exception(
            "failed to apply %s (%s), will retry", env.event_type, env.event_id
        )
        return Outcome.RETRY
    finally:
        session.close()
    if changed:
        log.info(
            "applied %s (%s) for %s", env.event_type, env.event_id, env.aggregate_id
        )
    return Outcome.ACK if changed else Outcome.IGNORED


class EventConsumer:
    def __init__(self, settings: Settings):
        self.s = settings
        self.connection: aio_pika.abc.AbstractRobustConnection | None = None

    @property
    def connected(self) -> bool:
        return self.connection is not None and self.connection.connected.is_set()

    async def handle(self, message: aio_pika.abc.AbstractIncomingMessage) -> None:
        outcome = await asyncio.to_thread(process, message.body, message.routing_key)
        if outcome == Outcome.REJECT:
            await message.reject(requeue=False)
        elif outcome == Outcome.RETRY:
            attempt = int((message.headers or {}).get("x-delivery-count", 0) or 0)
            await asyncio.sleep(min(2**attempt, 10))
            await message.nack(requeue=True)
        else:
            await message.ack()

    async def run(self) -> None:
        while True:
            try:
                self.connection = await aio_pika.connect_robust(self.s.rabbitmq_url)
                channel = await self.connection.channel()
                await channel.set_qos(prefetch_count=self.s.rabbitmq_prefetch)
                for name in (self.s.appointment_queue, self.s.rating_queue):
                    queue = await channel.declare_queue(name, passive=True)
                    await queue.consume(self.handle)
                    log.info("consuming from %s", name)
                await asyncio.Future()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("consumer stopped (%s), reconnecting in 5s", e)
                await self.close()
                await asyncio.sleep(5)

    async def close(self) -> None:
        if self.connection:
            await self.connection.close()
            self.connection = None
