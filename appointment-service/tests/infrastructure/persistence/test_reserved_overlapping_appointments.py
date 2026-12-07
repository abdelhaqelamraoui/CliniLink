
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.infrastructure.persistence import Base
from app.infrastructure.persistence.appointment_model import AppointmentModel
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = testing_session()

    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def create_appointment_model(
    *,
    doctor_id,
    start_at,
    end_at,
    status="RESERVED",
):
    return AppointmentModel(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=doctor_id,
        facility_id=uuid4(),
        start_at=start_at,
        end_at=end_at,
        price_amount=Decimal("45.00"),
        price_currency="EUR",
        status=status,
        version=1,
    )


def test_finds_appointment_fully_inside_period(db_session):
    doctor_id = uuid4()

    appointment = create_appointment_model(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 15, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 45, tzinfo=timezone.utc),
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert len(result) == 1
    assert result[0].id == appointment.id
    assert result[0].status == AppointmentStatus.RESERVED


def test_finds_appointment_overlapping_period_start(db_session):
    doctor_id = uuid4()

    appointment = create_appointment_model(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 9, 45, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 15, tzinfo=timezone.utc),
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert len(result) == 1
    assert result[0].id == appointment.id


def test_finds_appointment_overlapping_period_end(db_session):
    doctor_id = uuid4()

    appointment = create_appointment_model(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 45, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 15, tzinfo=timezone.utc),
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert len(result) == 1
    assert result[0].id == appointment.id


def test_does_not_find_appointment_ending_at_period_start(db_session):
    doctor_id = uuid4()

    appointment = create_appointment_model(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 9, 30, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert result == []


def test_does_not_find_appointment_starting_at_period_end(db_session):
    doctor_id = uuid4()

    appointment = create_appointment_model(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 30, tzinfo=timezone.utc),
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert result == []


def test_does_not_find_appointments_for_another_doctor(db_session):
    appointment = create_appointment_model(
        doctor_id=uuid4(),
        start_at=datetime(2027, 3, 1, 10, 15, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 45, tzinfo=timezone.utc),
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=uuid4(),
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert result == []


def test_does_not_find_non_reserved_appointments(db_session):
    doctor_id = uuid4()

    appointment = create_appointment_model(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 15, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 45, tzinfo=timezone.utc),
        status="CANCELLED",
    )

    db_session.add(appointment)
    db_session.commit()

    repository = SqlAlchemyAppointmentRepository(db_session)

    result = repository.find_reserved_overlapping_period(
        doctor_id=doctor_id,
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
    )

    assert result == []


@pytest.mark.parametrize(
    ("start_at", "end_at"),
    [
        (
            datetime(2027, 3, 1, 10, 0),
            datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
        ),
        (
            datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
            datetime(2027, 3, 1, 11, 0),
        ),
        (
            datetime(2027, 3, 1, 11, 0, tzinfo=timezone.utc),
            datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        ),
        (
            datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
            datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        ),
    ],
)
def test_rejects_invalid_period(db_session, start_at, end_at):
    repository = SqlAlchemyAppointmentRepository(db_session)

    with pytest.raises(ValueError):
        repository.find_reserved_overlapping_period(
            doctor_id=uuid4(),
            start_at=start_at,
            end_at=end_at,
        )
