from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.application.ports.event_publisher import EventPublisher
from app.application.services.outbox_worker import OutboxWorker
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.models import (
    DoctorModel,
    OutboxEventModel,
)


class FakeEventPublisher(EventPublisher):
    def __init__(self, should_fail: bool = False) -> None:
        self.published_messages: list[tuple[Mapping[str, object], str]] = []
        self.should_fail = should_fail

    def publish(
        self,
        envelope: Mapping[str, object],
        routing_key: str,
    ) -> None:
        if self.should_fail:
            raise RuntimeError("Simulated RabbitMQ failure")

        self.published_messages.append((envelope, routing_key))


@pytest.fixture
def session_factory():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        doctor = DoctorModel(
            id=uuid4(),
            user_id=uuid4(),
            facility_id=uuid4(),
            name="Test Doctor",
            specialty="General Medicine",
            consultation_price=50.00,
            currency="EUR",
            average_rating=0.0,
            rating_count=0,
        )
        session.add(doctor)
        session.commit()

    def factory():
        return Session(engine)

    yield factory

    Base.metadata.drop_all(engine)
    engine.dispose()


def add_outbox_event(session_factory, event_id=None):
    event_id = event_id or uuid4()
    now = datetime.now(UTC)

    with session_factory() as session:
        session.add(
            OutboxEventModel(
                event_id=event_id,
                event_type="DoctorAbsenceRecorded",
                event_version=1,
                aggregate_id=uuid4(),
                aggregate_version=1,
                occurred_at=now,
                correlation_id=uuid4(),
                producer="doctor-availability-service",
                routing_key="doctor.absence_recorded",
                payload={"doctor_id": str(uuid4())},
                status="PENDING",
                attempts=0,
                created_at=now,
            )
        )
        session.commit()

    return event_id


def test_worker_publishes_pending_event_and_marks_it_published(
    session_factory,
) -> None:
    event_id = add_outbox_event(session_factory)
    publisher = FakeEventPublisher()
    worker = OutboxWorker(session_factory, publisher)

    published_count = worker.publish_pending()

    assert published_count == 1
    assert len(publisher.published_messages) == 1

    envelope, routing_key = publisher.published_messages[0]
    assert envelope["event_id"] == str(event_id)
    assert envelope["event_type"] == "DoctorAbsenceRecorded"
    assert routing_key == "doctor.absence_recorded"

    with session_factory() as session:
        stored_event = session.get(OutboxEventModel, event_id)

        assert stored_event is not None
        assert stored_event.status == "PUBLISHED"
        assert stored_event.published_at is not None
        assert stored_event.attempts == 0
        assert stored_event.last_error is None


def test_worker_keeps_failed_event_pending_for_retry(session_factory) -> None:
    event_id = add_outbox_event(session_factory)
    publisher = FakeEventPublisher(should_fail=True)
    worker = OutboxWorker(session_factory, publisher)

    published_count = worker.publish_pending()

    assert published_count == 0

    with session_factory() as session:
        stored_event = session.get(OutboxEventModel, event_id)

        assert stored_event is not None
        assert stored_event.status == "PENDING"
        assert stored_event.attempts == 1
        assert stored_event.last_error == "Simulated RabbitMQ failure"
        assert stored_event.published_at is None


def test_worker_respects_batch_size(session_factory) -> None:
    event_ids = [add_outbox_event(session_factory) for _ in range(3)]
    publisher = FakeEventPublisher()
    worker = OutboxWorker(
        session_factory,
        publisher,
        batch_size=2,
    )

    published_count = worker.publish_pending()

    assert published_count == 2
    assert len(publisher.published_messages) == 2

    with session_factory() as session:
        events = session.scalars(
            select(OutboxEventModel).where(OutboxEventModel.event_id.in_(event_ids))
        ).all()

    assert sum(event.status == "PUBLISHED" for event in events) == 2
    assert sum(event.status == "PENDING" for event in events) == 1


def test_worker_rejects_invalid_configuration(session_factory) -> None:
    publisher = FakeEventPublisher()

    with pytest.raises(ValueError, match="batch_size"):
        OutboxWorker(session_factory, publisher, batch_size=0)

    with pytest.raises(ValueError, match="poll_interval"):
        OutboxWorker(session_factory, publisher, poll_interval=0)
