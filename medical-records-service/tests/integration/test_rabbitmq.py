"""The consumer and the relay on a real broker, with queues set up like
message-broker/definitions.json (quorum, three deliveries, dead-letter queue)."""

import asyncio
import contextlib
import json
import uuid
from dataclasses import dataclass

import aio_pika
import pytest
from aio_pika import ExchangeType
from sqlalchemy import select

from app import consumer, relay
from app.application import events
from app.config import Settings
from app.consumer import EventConsumer, Outcome
from app.domain.entities.medical_report import MedicalReport
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork
from app.models import CompletedVisitModel, OutboxModel
from tests.contracts import validate
from tests.factories import visit
from tests.infrastructure.test_consumer import event

KEY = "appointment.completed"


@dataclass
class Broker:
    settings: Settings
    exchange: aio_pika.abc.AbstractExchange
    dead: aio_pika.abc.AbstractQueue
    out: aio_pika.abc.AbstractQueue

    async def send(self, body: bytes) -> None:
        await self.exchange.publish(aio_pika.Message(body), routing_key=KEY)


@contextlib.asynccontextmanager
async def broker(url: str):
    name = f"ms5-test-{uuid.uuid4().hex[:8]}"
    connection = await aio_pika.connect(url)
    async with connection:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(f"{name}.events", ExchangeType.TOPIC)
        dlx = await channel.declare_exchange(f"{name}.dlx", ExchangeType.DIRECT)
        main = await channel.declare_queue(
            f"{name}.completed",
            durable=True,
            arguments={
                "x-queue-type": "quorum",
                "x-delivery-limit": 3,
                "x-dead-letter-exchange": dlx.name,
                "x-dead-letter-routing-key": "dead",
            },
        )
        dead = await channel.declare_queue(f"{name}.dlq")
        out = await channel.declare_queue(f"{name}.created")
        await main.bind(exchange, KEY)
        await dead.bind(dlx, "dead")
        await out.bind(exchange, "report.created")
        settings = Settings(
            rabbitmq_url=url,
            events_exchange=exchange.name,
            completed_queue=main.name,
            outbox_poll_seconds=0.05,
        )
        try:
            yield Broker(settings, exchange, dead, out)
        finally:
            for queue in (main, dead, out):
                await queue.delete(if_unused=False, if_empty=False)
            for e in (exchange, dlx):
                await e.delete()


@contextlib.asynccontextmanager
async def running(coroutine):
    task = asyncio.create_task(coroutine)
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def eventually(probe, seconds: float = 20):
    async with asyncio.timeout(seconds):
        while not (found := await probe()):
            await asyncio.sleep(0.05)
        return found


def test_a_completed_visit_is_recorded_and_a_bad_event_is_dead_lettered(
    sessions, rabbitmq_url, monkeypatch
):
    monkeypatch.setattr(consumer, "SessionLocal", sessions)
    appointment = uuid.uuid4()

    async def recorded():
        with sessions() as db:
            return db.scalars(select(CompletedVisitModel.appointment_id)).all()

    async def scenario():
        async with broker(rabbitmq_url) as b:
            service = EventConsumer(b.settings)
            async with running(service.run()):
                await b.send(b"not json")
                await b.send(json.dumps(event(appointment)).encode())
                assert await eventually(recorded) == [appointment]
                assert service.connected
                dead = await eventually(lambda: b.dead.get(fail=False, no_ack=True))
                assert dead.body == b"not json"
            await service.close()

    asyncio.run(scenario())


def test_an_event_that_keeps_failing_ends_in_the_dead_letter_queue(rabbitmq_url, monkeypatch):
    attempts = []

    def failing(body, routing_key):
        attempts.append(routing_key)
        return Outcome.RETRY

    monkeypatch.setattr(consumer, "process", failing)

    async def scenario():
        async with broker(rabbitmq_url) as b:
            service = EventConsumer(b.settings)
            async with running(service.run()):
                await b.send(b"kept")
                dead = await eventually(lambda: b.dead.get(fail=False, no_ack=True), 40)
                assert dead.body == b"kept"
            await service.close()

    asyncio.run(scenario())
    assert len(attempts) >= 3


def test_the_relay_publishes_a_committed_report(sessions, rabbitmq_url, monkeypatch):
    monkeypatch.setattr(relay, "SessionLocal", sessions)
    with sessions() as db:
        uow = SqlAlchemyUnitOfWork(db)
        report = MedicalReport.write(visit(), diagnosis="Mild hypertension", doctor_notes="Private")
        uow.report_repository.add(report)
        uow.record_event(events.CREATED, report, events.payload(report), "req-1")
        uow.commit()

    async def published():
        with sessions() as db:
            return db.scalars(select(OutboxModel.published_at)).one()

    async def scenario():
        async with broker(rabbitmq_url) as b:
            async with running(relay.run_relay(b.settings)):
                message = await eventually(lambda: b.out.get(fail=False, no_ack=True))
                await eventually(published)
            return message

    message = asyncio.run(scenario())
    envelope = json.loads(message.body)
    validate(envelope, "report/report-created.schema.json")
    assert envelope["payload"]["report_id"] == str(report.id)
    assert b"hypertension" not in message.body and b"Private" not in message.body


@pytest.fixture(autouse=True)
def _needs_broker(rabbitmq_url):
    """Skips the whole file before any database is created."""
