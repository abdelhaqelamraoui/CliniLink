"""The outbox relay with a simulated exchange."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import aio_pika
import pytest
from sqlalchemy import select

from app.application import events
from app.db import Base, SessionLocal, engine
from app.domain.entities.medical_report import MedicalReport
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork
from app.models import OutboxModel
from app.relay import publish_pending
from tests.factories import visit


@pytest.fixture(autouse=True)
def tables():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


class Exchange:
    def __init__(self, fail_after: int | None = None) -> None:
        self.sent: list[tuple[str, aio_pika.Message]] = []
        self.fail_after = fail_after

    async def publish(self, message, routing_key):
        if self.fail_after is not None and len(self.sent) >= self.fail_after:
            raise ConnectionError("broker down")
        self.sent.append((routing_key, message))


def queue_events(count: int) -> None:
    with SessionLocal() as db:
        uow = SqlAlchemyUnitOfWork(db)
        for _ in range(count):
            report = MedicalReport.write(visit(), diagnosis="Mild hypertension")
            uow.report_repository.add(report)
            uow.record_event(events.CREATED, report, events.payload(report), "req-1")
        uow.commit()
        start = datetime.now(UTC)
        for i, row in enumerate(db.scalars(select(OutboxModel))):
            row.created_at = start + timedelta(seconds=i)
        db.commit()


def rows() -> list[OutboxModel]:
    with SessionLocal() as db:
        return list(db.scalars(select(OutboxModel).order_by(OutboxModel.created_at)))


def test_a_committed_event_is_published_once():
    queue_events(1)
    exchange = Exchange()
    assert asyncio.run(publish_pending(exchange)) == 1
    assert asyncio.run(publish_pending(exchange)) == 0
    ((routing_key, message),) = exchange.sent
    (row,) = rows()
    assert routing_key == "report.created"
    assert json.loads(message.body) == row.envelope
    assert message.message_id == str(row.event_id) and message.correlation_id == "req-1"
    assert message.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    assert row.published_at is not None and row.attempts == 1


def test_events_wait_while_the_broker_is_down_and_keep_their_order():
    queue_events(3)
    assert asyncio.run(publish_pending(Exchange(fail_after=1))) == 1
    first, second, third = rows()
    assert first.published_at is not None
    assert second.published_at is None and second.last_error == "broker down"
    assert third.published_at is None and third.attempts == 0

    back = Exchange()
    assert asyncio.run(publish_pending(back)) == 2
    assert [m.message_id for _, m in back.sent] == [str(second.event_id), str(third.event_id)]
