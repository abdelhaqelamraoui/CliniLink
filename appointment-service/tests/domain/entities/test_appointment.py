
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    AppointmentCancellationError,
    AppointmentReschedulingError,
    InvalidAppointmentPriceError,
    InvalidAppointmentTimeError,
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
    with pytest.raises(InvalidAppointmentTransitionError):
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

    with pytest.raises(InvalidAppointmentTransitionError):
        appointment.transition_to(AppointmentStatus.RESERVED)


def test_status_cannot_be_assigned_directly(appointment):
    with pytest.raises(AttributeError):
        appointment.status = AppointmentStatus.RESERVED


def test_reschedule_changes_time_and_increments_version(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    new_start_at = datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc)
    new_end_at = new_start_at + timedelta(minutes=45)

    appointment.reschedule(new_start_at, new_end_at)

    assert appointment.start_at == new_start_at
    assert appointment.end_at == new_end_at
    assert appointment.version == 2
    assert appointment.status == AppointmentStatus.RESERVED


def test_reschedule_rejects_non_reserved_appointment(appointment):
    new_start_at = datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc)
    new_end_at = new_start_at + timedelta(minutes=30)

    with pytest.raises(AppointmentReschedulingError):
        appointment.reschedule(new_start_at, new_end_at)


def test_reschedule_rejects_same_time(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    with pytest.raises(AppointmentReschedulingError):
        appointment.reschedule(appointment.start_at, appointment.end_at)


def test_appointment_rejects_end_before_start():
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    end_at = start_at - timedelta(minutes=30)

    with pytest.raises(InvalidAppointmentTimeError):
        Appointment(
            id=uuid4(),
            patient_id=uuid4(),
            doctor_id=uuid4(),
            facility_id=uuid4(),
            start_at=start_at,
            end_at=end_at,
            price=Money(Decimal("50.00"), "EUR"),
        )


def test_appointment_rejects_equal_start_and_end():
    appointment_time = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    with pytest.raises(InvalidAppointmentTimeError):
        Appointment(
            id=uuid4(),
            patient_id=uuid4(),
            doctor_id=uuid4(),
            facility_id=uuid4(),
            start_at=appointment_time,
            end_at=appointment_time,
            price=Money(Decimal("50.00"), "EUR"),
        )


def test_appointment_rejects_naive_datetime():
    start_at = datetime(2027, 3, 15, 10, 0)
    end_at = datetime(2027, 3, 15, 10, 30)

    with pytest.raises(InvalidAppointmentTimeError):
        Appointment(
            id=uuid4(),
            patient_id=uuid4(),
            doctor_id=uuid4(),
            facility_id=uuid4(),
            start_at=start_at,
            end_at=end_at,
            price=Money(Decimal("50.00"), "EUR"),
        )


def test_reserved_appointment_can_be_cancelled(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    cancelled_by = uuid4()
    appointment.cancel(
        reason="Patient request",
        cancelled_by=cancelled_by,
    )

    assert appointment.status == AppointmentStatus.CANCELLED
    assert appointment.cancellation_reason == "Patient request"
    assert appointment.cancelled_by == cancelled_by
    assert appointment.version == 2


def test_requested_appointment_cannot_be_cancelled(appointment):
    with pytest.raises(AppointmentCancellationError):
        appointment.cancel(
            reason="Patient request",
            cancelled_by=uuid4(),
        )

    assert appointment.status == AppointmentStatus.REQUESTED
    assert appointment.version == 1


def test_cancelled_appointment_cannot_be_cancelled_again(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    appointment.cancel(
        reason="Patient request",
        cancelled_by=uuid4(),
    )

    with pytest.raises(AppointmentCancellationError):
        appointment.cancel(
            reason="Another cancellation",
            cancelled_by=uuid4(),
        )

    assert appointment.status == AppointmentStatus.CANCELLED
    assert appointment.version == 2


@pytest.mark.parametrize("reason", ["", " ", "   "])
def test_cancellation_rejects_empty_reason(appointment, reason):
    appointment.transition_to(AppointmentStatus.RESERVED)

    with pytest.raises(AppointmentCancellationError):
        appointment.cancel(
            reason=reason,
            cancelled_by=uuid4(),
        )

    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.cancellation_reason is None
    assert appointment.cancelled_by is None
    assert appointment.version == 1


def test_cancellation_rejects_invalid_actor_id(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    with pytest.raises(AppointmentCancellationError):
        appointment.cancel(
            reason="Patient request",
            cancelled_by="not-a-uuid",
        )

    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.cancellation_reason is None
    assert appointment.cancelled_by is None
    assert appointment.version == 1


# Automatic cancellation tests


def test_reserved_appointment_can_be_cancelled_automatically(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    appointment.cancel_automatically(
        reason="Doctor availability changed"
    )

    assert appointment.status == AppointmentStatus.CANCELLED
    assert appointment.cancellation_reason == "Doctor availability changed"
    assert appointment.cancelled_by is None
    assert appointment.version == 2


def test_automatic_cancellation_strips_reason_whitespace(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    appointment.cancel_automatically(
        reason="  Doctor availability changed  "
    )

    assert appointment.cancellation_reason == "Doctor availability changed"


def test_requested_appointment_cannot_be_cancelled_automatically(appointment):
    with pytest.raises(AppointmentCancellationError):
        appointment.cancel_automatically(
            reason="Doctor availability changed"
        )

    assert appointment.status == AppointmentStatus.REQUESTED
    assert appointment.cancellation_reason is None
    assert appointment.cancelled_by is None
    assert appointment.version == 1


@pytest.mark.parametrize("reason", ["", " ", "   "])
def test_automatic_cancellation_rejects_empty_reason(appointment, reason):
    appointment.transition_to(AppointmentStatus.RESERVED)

    with pytest.raises(AppointmentCancellationError):
        appointment.cancel_automatically(reason=reason)

    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.cancellation_reason is None
    assert appointment.cancelled_by is None
    assert appointment.version == 1


def test_cancelled_appointment_cannot_be_cancelled_automatically_again(
    appointment,
):
    appointment.transition_to(AppointmentStatus.RESERVED)

    appointment.cancel_automatically(
        reason="Doctor availability changed"
    )

    with pytest.raises(AppointmentCancellationError):
        appointment.cancel_automatically(
            reason="Another availability change"
        )

    assert appointment.status == AppointmentStatus.CANCELLED
    assert appointment.cancellation_reason == "Doctor availability changed"
    assert appointment.cancelled_by is None
    assert appointment.version == 2


# Automatic expiration tests


def test_appointment_does_not_expire_before_threshold(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    now = datetime(2027, 3, 15, 10, 5, 59, tzinfo=timezone.utc)

    expired = appointment.expire_if_overdue(now)

    assert expired is False
    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.version == 1


def test_appointment_does_not_expire_exactly_at_threshold(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    # A 30-minute appointment has a 6-minute threshold.
    now = datetime(2027, 3, 15, 10, 6, tzinfo=timezone.utc)

    expired = appointment.expire_if_overdue(now)

    assert expired is False
    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.version == 1


def test_appointment_expires_after_threshold(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    now = datetime(2027, 3, 15, 10, 6, 1, tzinfo=timezone.utc)

    expired = appointment.expire_if_overdue(now)

    assert expired is True
    assert appointment.status == AppointmentStatus.EXPIRED
    assert appointment.version == 2


def test_checked_in_appointment_does_not_expire(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    appointment.checked_in_at = datetime(
        2027, 3, 15, 10, 5, tzinfo=timezone.utc
    )

    now = datetime(2027, 3, 15, 10, 20, tzinfo=timezone.utc)

    expired = appointment.expire_if_overdue(now)

    assert expired is False
    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.version == 1


def test_non_reserved_appointment_does_not_expire(appointment):
    now = datetime(2027, 3, 15, 10, 20, tzinfo=timezone.utc)

    expired = appointment.expire_if_overdue(now)

    assert expired is False
    assert appointment.status == AppointmentStatus.REQUESTED
    assert appointment.version == 1


def test_expired_appointment_cannot_expire_again(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    now = datetime(2027, 3, 15, 10, 7, tzinfo=timezone.utc)

    first_result = appointment.expire_if_overdue(now)
    second_result = appointment.expire_if_overdue(now)

    assert first_result is True
    assert second_result is False
    assert appointment.status == AppointmentStatus.EXPIRED
    assert appointment.version == 2


def test_expiration_rejects_naive_current_time(appointment):
    appointment.transition_to(AppointmentStatus.RESERVED)

    now = datetime(2027, 3, 15, 10, 10)

    with pytest.raises(InvalidAppointmentTimeError):
        appointment.expire_if_overdue(now)
