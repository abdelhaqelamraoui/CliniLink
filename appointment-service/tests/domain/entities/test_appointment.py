
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money


@pytest.fixture
def appointment():
    return Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        slot_id=uuid4(),
        price=Money(Decimal("50.00"), "EUR"),
    )


def test_appointment_starts_as_requested(appointment):
    assert appointment.status == AppointmentStatus.REQUESTED
    assert appointment.version == 1
    assert appointment.checked_in_at is None


def test_requested_can_become_reserved(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    assert appointment.status == AppointmentStatus.RESERVED


def test_requested_can_become_rejected(appointment):
    appointment.transition_to(AppointmentStatus.REJECTED)

    assert appointment.status == AppointmentStatus.REJECTED


def test_reserved_can_become_completed(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)
    appointment.transition_to(AppointmentStatus.COMPLETED)

    assert appointment.status == AppointmentStatus.COMPLETED


def test_invalid_transition_is_rejected(appointment):
    with pytest.raises(ValueError):
        appointment.transition_to(AppointmentStatus.COMPLETED)


@pytest.mark.parametrize(
    "terminal_status",
    [
        AppointmentStatus.REJECTED,
        AppointmentStatus.CANCELLED,
        AppointmentStatus.COMPLETED,
        AppointmentStatus.EXPIRED,
    ],
)
def test_terminal_statuses_cannot_transition(appointment, terminal_status):
    if terminal_status == AppointmentStatus.REJECTED:
        appointment.transition_to(AppointmentStatus.REJECTED)
    else:
        appointment.transition_to(AppointmentStatus.RESERVED)
        appointment.transition_to(terminal_status)

    with pytest.raises(ValueError):
        appointment.transition_to(AppointmentStatus.RESERVED)


def test_status_cannot_be_assigned_directly(appointment):
    with pytest.raises(AttributeError):
        appointment.status = AppointmentStatus.RESERVED


def test_reschedule_changes_slot_and_increments_version(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)
    new_slot_id = uuid4()

    appointment.reschedule(new_slot_id)

    assert appointment.slot_id == new_slot_id
    assert appointment.version == 2
    assert appointment.status == AppointmentStatus.RESERVED


def test_reschedule_rejects_non_reserved_appointment(appointment):
    with pytest.raises(ValueError):
        appointment.reschedule(uuid4())


def test_reschedule_rejects_same_slot(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    with pytest.raises(ValueError):
        appointment.reschedule(appointment.slot_id)
