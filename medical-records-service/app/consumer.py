"""Consumes medical-records-service.appointment-completed (appointment.completed), declared
in message-broker/definitions.json, into the completed_visits projection.

Ack only after the commit; malformed messages go straight to the dead-letter queue;
transient failures are requeued and dead-lettered by RabbitMQ after 3 deliveries."""

import asyncio
import enum
import logging
from datetime import date, datetime
from uuid import UUID

import aio_pika
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.db import SessionLocal
from app.models import CompletedVisitModel, ProcessedEventModel

log = logging.getLogger(__name__)


class Outcome(enum.StrEnum):
    ACK = "ack"
    IGNORED = "ignored"
    REJECT = "reject"
    RETRY = "retry"


class CompletedPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    patient_id: UUID
    doctor_id: UUID
    appointment_date: date


class Envelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: UUID
    aggregate_id: UUID
    occurred_at: datetime
    payload: CompletedPayload


def process(body: bytes, routing_key: str | None) -> Outcome:
    """Synchronous: run it in a worker thread."""
    if routing_key != "appointment.completed":
        log.info("ignoring %s", routing_key)
        return Outcome.IGNORED
    try:
        env = Envelope.model_validate_json(body)
    except ValidationError as e:
        log.error("rejecting invalid appointment.completed: %s", e)
        return Outcome.REJECT
    session = SessionLocal()
    try:
        if session.get(ProcessedEventModel, env.event_id) is not None:
            return Outcome.IGNORED
        session.add(ProcessedEventModel(event_id=env.event_id))
        if session.get(CompletedVisitModel, env.aggregate_id) is None:
            p = env.payload
            session.add(
                CompletedVisitModel(
                    appointment_id=env.aggregate_id,
                    patient_id=p.patient_id,
                    doctor_id=p.doctor_id,
                    visit_date=p.appointment_date,
                    completed_at=env.occurred_at,
                )
            )
        session.commit()
    except IntegrityError:  # the same event applied by another replica meanwhile
        session.rollback()
        return Outcome.IGNORED
    except Exception:
        session.rollback()
        log.exception("failed to record completed visit %s, will retry", env.aggregate_id)
        return Outcome.RETRY
    finally:
        session.close()
    log.info("visit %s completed: a report can be written", env.aggregate_id)
    return Outcome.ACK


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
                queue = await channel.declare_queue(self.s.completed_queue, passive=True)
                await queue.consume(self.handle)
                log.info("consuming from %s", self.s.completed_queue)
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
