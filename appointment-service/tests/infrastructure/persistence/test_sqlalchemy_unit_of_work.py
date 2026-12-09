
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.application.dto.outbox_event import OutboxEvent
from app.infrastructure.persistence.appointment_model import (
    AppointmentModel,
)
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.outbox_event_model import (
    OutboxEventModel,
)
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = testing_session()

    yield session

    session.close()
    engine.dispose()


def create_test_event(aggregate_id: UUID | None = None) -> OutboxEvent:
    return OutboxEvent(
        event_id=uuid4(),
        event_type="AppointmentBooked",
        event_version=1,
        aggregate_id=aggregate_id or uuid4(),
        aggregate_version=1,
        occurred_at=datetime.now(timezone.utc),
        correlation_id="test-correlation-id",
        producer="appointment-service",
        payload={"patient_id": str(uuid4())},
    )


def create_test_appointment() -> AppointmentModel:
    start_at = datetime.now(timezone.utc)

    return AppointmentModel(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price_amount=Decimal("60.00"),
        price_currency="EUR",
        status="RESERVED",
        version=1,
    )


def test_unit_of_work_uses_the_provided_session(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    assert unit_of_work.session is db_session
    assert unit_of_work.appointment_repository.session is db_session
    assert unit_of_work.outbox_repository.session is db_session


def test_commit_persists_transaction(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    db_session.execute(
        text("CREATE TABLE transaction_test (id INTEGER PRIMARY KEY)")
    )
    db_session.execute(
        text("INSERT INTO transaction_test (id) VALUES (1)")
    )

    unit_of_work.commit()

    result = db_session.execute(
        text("SELECT id FROM transaction_test")
    ).scalar_one()

    assert result == 1


def test_rollback_discards_transaction(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    db_session.execute(
        text("CREATE TABLE transaction_test (id INTEGER PRIMARY KEY)")
    )
    unit_of_work.commit()

    db_session.execute(
        text("INSERT INTO transaction_test (id) VALUES (1)")
    )

    unit_of_work.rollback()

    result = db_session.execute(
        text("SELECT COUNT(*) FROM transaction_test")
    ).scalar_one()

    assert result == 0


def test_outbox_repository_adds_event_to_current_transaction(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)
    event = create_test_event()

    unit_of_work.outbox_repository.add(event)

    stored_event = db_session.get(
        OutboxEventModel,
        event.event_id,
    )

    assert stored_event is not None
    assert stored_event.event_type == "AppointmentBooked"
    assert stored_event.aggregate_id == event.aggregate_id
    assert stored_event.payload == event.payload
    assert stored_event.published_at is None


def test_outbox_event_is_persisted_after_commit(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)
    event = create_test_event()

    unit_of_work.outbox_repository.add(event)
    unit_of_work.commit()
    db_session.expire_all()

    stored_event = db_session.get(
        OutboxEventModel,
        event.event_id,
    )

    assert stored_event is not None
    assert stored_event.event_id == event.event_id


def test_outbox_event_is_removed_by_rollback(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)
    event = create_test_event()

    unit_of_work.outbox_repository.add(event)
    unit_of_work.rollback()

    stored_events = db_session.scalars(
        select(OutboxEventModel)
    ).all()

    assert stored_events == []


def test_appointment_and_outbox_event_commit_together(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    appointment = create_test_appointment()
    event = create_test_event(aggregate_id=appointment.id)

    db_session.add(appointment)
    unit_of_work.outbox_repository.add(event)

    unit_of_work.commit()
    db_session.expire_all()

    stored_appointment = db_session.get(
        AppointmentModel,
        appointment.id,
    )
    stored_event = db_session.get(
        OutboxEventModel,
        event.event_id,
    )

    assert stored_appointment is not None
    assert stored_event is not None
    assert stored_event.aggregate_id == stored_appointment.id


def test_appointment_and_outbox_event_rollback_together(db_session):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)

    appointment = create_test_appointment()
    event = create_test_event(aggregate_id=appointment.id)

    db_session.add(appointment)
    unit_of_work.outbox_repository.add(event)

    unit_of_work.rollback()

    stored_appointment = db_session.get(
        AppointmentModel,
        appointment.id,
    )
    stored_event = db_session.get(
        OutboxEventModel,
        event.event_id,
    )

    assert stored_appointment is None
    assert stored_event is None
