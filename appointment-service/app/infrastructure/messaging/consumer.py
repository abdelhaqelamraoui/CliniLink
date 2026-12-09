"""Consumes appointment-service.doctor-absence (doctor.absence_recorded), declared in
message-broker/definitions.json.

Ack only after the commit; malformed messages go straight to the dead-letter queue;
transient failures are requeued and dead-lettered by RabbitMQ after 3 deliveries."""

import asyncio
import enum
import logging
from datetime import date
from uuid import UUID

import aio_pika
from pydantic import BaseModel, ConfigDict, ValidationError

from app.application.use_cases.cancel_for_doctor_absence import (
    CancelForDoctorAbsenceUseCase,
    DoctorAbsence,
)
from app.config import Settings, get_settings
from app.infrastructure.persistence.database import SessionLocal
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork

log = logging.getLogger(__name__)


class Outcome(enum.StrEnum):
    ACK = "ack"
    IGNORED = "ignored"
    REJECT = "reject"
    RETRY = "retry"


class AbsencePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    absence_id: UUID
    doctor_id: UUID
    from_date: date
    to_date: date


class Envelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    event_id: UUID
    event_type: str
    correlation_id: str | None = None
    payload: AbsencePayload


def process(body: bytes, routing_key: str | None) -> Outcome:
    """Synchronous: run it in a worker thread."""
    if routing_key != "doctor.absence_recorded":
        log.info("ignoring %s", routing_key)
        return Outcome.IGNORED
    try:
        env = Envelope.model_validate_json(body)
    except ValidationError as e:
        log.error("rejecting invalid doctor.absence_recorded: %s", e)
        return Outcome.REJECT
    p = env.payload
    if p.from_date > p.to_date:
        log.error("rejecting absence %s: ends before it starts", p.absence_id)
        return Outcome.REJECT
    session = SessionLocal()
    try:
        cancelled = CancelForDoctorAbsenceUseCase(
            SqlAlchemyUnitOfWork(session), get_settings().policy()
        ).execute(
            DoctorAbsence(
                event_id=env.event_id,
                correlation_id=env.correlation_id,
                absence_id=p.absence_id,
                doctor_id=p.doctor_id,
                from_date=p.from_date,
                to_date=p.to_date,
            )
        )
    except Exception:
        log.exception("failed to apply absence %s, will retry", p.absence_id)
        return Outcome.RETRY
    finally:
        session.close()
    log.info("absence %s: %s appointments cancelled", p.absence_id, cancelled)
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
                queue = await channel.declare_queue(self.s.absence_queue, passive=True)
                await queue.consume(self.handle)
                log.info("consuming from %s", self.s.absence_queue)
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
