
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.application.exceptions.appointment_exceptions import (
    AppointmentSlotConflictError,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)
from app.infrastructure.persistence.database import engine as development_engine


@pytest.fixture
def postgres_session():
    test_url = development_engine.url.set(
        database="clinilink_appointments_integration_test"
    )
    test_engine = create_engine(test_url)

    testing_session_local = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )

    session = testing_session_local()

    try:
        yield session
    finally:
        session.rollback()
        session.close()
        test_engine.dispose()


def create_appointment(
    *,
    doctor_id: UUID | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> Appointment:
    start = start_at or datetime(
        2027, 3, 1, 10, 0, tzinfo=timezone.utc
    )
    end = end_at or start + timedelta(minutes=30)

    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=doctor_id or uuid4(),
        facility_id=uuid4(),
        start_at=start,
        end_at=end,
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


def test_postgres_rejects_overlapping_reserved_appointments_for_same_doctor(
    postgres_session,
):
    doctor_id = uuid4()

    first = create_appointment(doctor_id=doctor_id)
    overlapping = create_appointment(
        doctor_id=doctor_id,
        start_at=datetime(
            2027, 3, 1, 10, 15, tzinfo=timezone.utc
        ),
    )

    repository = SqlAlchemyAppointmentRepository(postgres_session)

    repository.save(first)

    with pytest.raises(AppointmentSlotConflictError):
        repository.save(overlapping)


def test_postgres_allows_adjacent_reserved_appointments_for_same_doctor(
    postgres_session,
):
    doctor_id = uuid4()

    first = create_appointment(doctor_id=doctor_id)
    adjacent = create_appointment(
        doctor_id=doctor_id,
        start_at=datetime(
            2027, 3, 1, 10, 30, tzinfo=timezone.utc
        ),
    )

    repository = SqlAlchemyAppointmentRepository(postgres_session)

    repository.save(first)
    repository.save(adjacent)

    assert repository.get_by_id(first.id) is not None
    assert repository.get_by_id(adjacent.id) is not None


def test_postgres_allows_overlapping_appointments_for_different_doctors(
    postgres_session,
):
    first = create_appointment()
    overlapping = create_appointment(
        start_at=datetime(
            2027, 3, 1, 10, 15, tzinfo=timezone.utc
        ),
    )

    assert first.doctor_id != overlapping.doctor_id

    repository = SqlAlchemyAppointmentRepository(postgres_session)

    repository.save(first)
    repository.save(overlapping)

    assert repository.get_by_id(first.id) is not None
    assert repository.get_by_id(overlapping.id) is not None
