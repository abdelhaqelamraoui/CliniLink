"""What the consumer answers the broker, and its handling of duplicates and failures."""

import asyncio
import json
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app import consumer
from app.config import Settings
from app.consumer import EventConsumer, Outcome, process
from app.db import Base, SessionLocal, engine
from app.models import CompletedVisitModel, ProcessedEventModel
from tests.contracts import validate
from tests.factories import DOCTOR, PATIENT

KEY = "appointment.completed"


@pytest.fixture(autouse=True)
def tables():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


def event(appointment_id: UUID, event_id: UUID | None = None) -> dict:
    return {
        "event_id": str(event_id or uuid4()),
        "event_type": "AppointmentCompleted",
        "event_version": 1,
        "aggregate_id": str(appointment_id),
        "aggregate_version": 3,
        "occurred_at": "2030-01-07T10:40:00Z",
        "correlation_id": "req-1",
        "producer": "appointment-service",
        "payload": {
            "patient_id": str(PATIENT),
            "doctor_id": str(DOCTOR),
            "facility_id": str(uuid4()),
            "resource_id": None,
            "appointment_date": "2030-01-07",
            "start_time": "10:00",
            "end_time": "10:30",
        },
    }


def visits() -> list[UUID]:
    with SessionLocal() as db:
        return list(db.scalars(select(CompletedVisitModel.appointment_id)))


class Message:
    def __init__(self, body: bytes, routing_key: str = KEY, headers: dict | None = None) -> None:
        self.body, self.routing_key, self.headers = body, routing_key, headers
        self.answers: list = []

    async def ack(self):
        self.answers.append("ack")

    async def reject(self, requeue):
        self.answers.append(("reject", requeue))

    async def nack(self, requeue):
        self.answers.append(("nack", requeue))


def handle(message: Message) -> list:
    asyncio.run(EventConsumer(Settings()).handle(message))
    return message.answers


def test_an_event_of_the_shared_contract_is_recorded_and_acknowledged():
    appointment = uuid4()
    envelope = event(appointment)
    validate(envelope, "appointment/appointment-completed.schema.json")
    assert handle(Message(json.dumps(envelope).encode())) == ["ack"]
    assert visits() == [appointment]


def test_a_redelivery_changes_nothing():
    body = json.dumps(event(uuid4())).encode()
    assert process(body, KEY) == Outcome.ACK
    assert process(body, KEY) == Outcome.IGNORED
    assert handle(Message(body)) == ["ack"]
    assert len(visits()) == 1


def test_a_second_event_for_the_same_visit_is_accepted():
    appointment = uuid4()
    for _ in range(2):
        assert process(json.dumps(event(appointment)).encode(), KEY) == Outcome.ACK
    assert visits() == [appointment]
    with SessionLocal() as db:
        assert len(db.scalars(select(ProcessedEventModel)).all()) == 2


@pytest.mark.parametrize("body", [b"not json", b"{}", json.dumps({"event_id": "x"}).encode()])
def test_a_malformed_event_goes_to_the_dead_letter_queue(body):
    assert handle(Message(body)) == [("reject", False)]
    assert visits() == []


def test_another_event_is_acknowledged_and_ignored():
    body = json.dumps(event(uuid4())).encode()
    assert handle(Message(body, "appointment.booked")) == ["ack"]
    assert visits() == []


@pytest.mark.parametrize(("deliveries", "wait"), [(None, 1), (1, 2), (2, 4), (9, 10)])
def test_a_database_failure_is_retried_later(monkeypatch, deliveries, wait):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    class Broken:
        def get(self, *_):
            raise RuntimeError("database down")

        def rollback(self): ...

        def close(self): ...

    monkeypatch.setattr(consumer, "SessionLocal", Broken)
    monkeypatch.setattr(consumer.asyncio, "sleep", sleep)
    headers = None if deliveries is None else {"x-delivery-count": deliveries}
    message = Message(json.dumps(event(uuid4())).encode(), headers=headers)
    assert handle(message) == [("nack", True)]
    assert waits == [wait]
