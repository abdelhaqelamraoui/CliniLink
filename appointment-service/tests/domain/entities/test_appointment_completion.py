
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    InvalidAppointmentTransitionError,
)
from app.domain.value_objects.money import Money


@pytest.fixture
def appointment():
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    return Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("50.00"), "EUR"),
    )


def test_reserved_appointment_can_be_completed(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    appointment.complete()

    assert appointment.status == AppointmentStatus.COMPLETED
    assert appointment.version == 2


def test_requested_appointment_cannot_be_completed(appointment):
    with pytest.raises(InvalidAppointmentTransitionError):
        appointment.complete()

    assert appointment.status == AppointmentStatus.REQUESTED
    assert appointment.version == 1


@pytest.mark.parametrize(
    "terminal_status",
    [
        AppointmentStatus.CANCELLED,
        AppointmentStatus.COMPLETED,
        AppointmentStatus.EXPIRED,
    ],
)
def test_terminal_appointment_cannot_be_completed(
    appointment,
    terminal_status,
):
    appointment.transition_to(AppointmentStatus.RESERVED)
    appointment.transition_to(terminal_status)

    original_version = appointment.version

    with pytest.raises(InvalidAppointmentTransitionError):
        appointment.complete()

    assert appointment.status == terminal_status
    assert appointment.version == original_version
