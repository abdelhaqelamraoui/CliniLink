
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.infrastructure.persistence import Base
from app.infrastructure.persistence.appointment_model import AppointmentModel
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)
from app.infrastructure.persistence.database import engine as development_engine


@pytest.fixture
def postgres_session():
    test_url = development_engine.url.set(
        database="clinilink_appointments_test"
    )
    test_engine = create_engine(test_url)

    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()
        test_engine.dispose()


def create_appointment() -> Appointment:
    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2026, 12, 10, 10, 30, tzinfo=timezone.utc),
        price=Money(amount=Decimal("45.00"), currency="EUR"),
    )
    appointment.transition_to(AppointmentStatus.RESERVED)
    return appointment


def test_postgres_save_and_get_by_id_preserves_timezone(
    postgres_session,
):
    appointment = create_appointment()
    repository = SqlAlchemyAppointmentRepository(postgres_session)

    repository.save(appointment)

    retrieved = repository.get_by_id(appointment.id)

    assert retrieved is not None
    assert retrieved.id == appointment.id
    assert retrieved.status == AppointmentStatus.RESERVED
    assert retrieved.price == Money(
        amount=Decimal("45.00"),
        currency="EUR",
    )

    assert retrieved.start_at.tzinfo is not None
    assert retrieved.start_at.utcoffset() is not None
    assert retrieved.end_at.tzinfo is not None
    assert retrieved.end_at.utcoffset() is not None

    assert retrieved.start_at == appointment.start_at
    assert retrieved.end_at == appointment.end_at
