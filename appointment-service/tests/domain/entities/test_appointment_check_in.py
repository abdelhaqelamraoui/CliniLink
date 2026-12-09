from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    InvalidAppointmentTimeError,
    InvalidAppointmentTransitionError,
)
from app.domain.value_objects.money import Money


@pytest.fixture
def reserved_appointment():
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("50.00"), "EUR"),
    )

    appointment.transition_to(AppointmentStatus.RESERVED)
    return appointment


def test_reserved_appointment_can_check_in(reserved_appointment):
    check_in_time = datetime(2027, 3, 15, 9, 55, tzinfo=timezone.utc)

    reserved_appointment.check_in(check_in_time)

    assert reserved_appointment.checked_in_at == check_in_time
    assert reserved_appointment.status == AppointmentStatus.RESERVED
    assert reserved_appointment.version == 2


def test_requested_appointment_cannot_check_in():
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("50.00"), "EUR"),
    )

    with pytest.raises(InvalidAppointmentTransitionError):
        appointment.check_in(start_at)

    assert appointment.checked_in_at is None
    assert appointment.version == 1


def test_appointment_cannot_check_in_twice(reserved_appointment):
    check_in_time = datetime(2027, 3, 15, 9, 55, tzinfo=timezone.utc)

    reserved_appointment.check_in(check_in_time)

    with pytest.raises(InvalidAppointmentTransitionError):
        reserved_appointment.check_in(check_in_time)

    assert reserved_appointment.checked_in_at == check_in_time
    assert reserved_appointment.version == 2


def test_check_in_rejects_naive_datetime(reserved_appointment):
    check_in_time = datetime(2027, 3, 15, 9, 55)

    with pytest.raises(InvalidAppointmentTimeError):
        reserved_appointment.check_in(check_in_time)

    assert reserved_appointment.checked_in_at is None
    assert reserved_appointment.version == 1