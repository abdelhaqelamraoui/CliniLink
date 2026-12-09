from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus as S
from app.domain.exceptions.appointment_exceptions import (
    AppointmentCancellationError,
    AppointmentCheckInError,
    AppointmentReschedulingError,
    InvalidAppointmentPriceError,
    InvalidAppointmentTimeError,
    InvalidAppointmentTransitionError,
    NoShowError,
)
from app.domain.value_objects.money import Money
from tests.conftest import at


def appointment(start: datetime | None = None, minutes: int = 30) -> Appointment:
    start = start or at(10)
    return Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start,
        end_at=start + timedelta(minutes=minutes),
        price=Money(Decimal("50"), "EUR"),
    )


def test_a_new_appointment_is_confirmed_at_version_1():
    a = appointment()
    assert (a.status, a.version, a.is_active) == (S.CONFIRMED, 1, True)


def test_times_must_be_aware_and_ordered():
    with pytest.raises(InvalidAppointmentTimeError):
        appointment(start=datetime(2030, 1, 7, 10))
    with pytest.raises(InvalidAppointmentTimeError):
        appointment(minutes=0)


def test_a_price_is_required():
    with pytest.raises(InvalidAppointmentPriceError):
        Appointment(uuid4(), uuid4(), uuid4(), uuid4(), at(10), at(10, 30), None)  # type: ignore[arg-type]


def test_status_cannot_be_assigned():
    with pytest.raises(AttributeError):
        appointment().status = S.COMPLETED  # type: ignore[misc]


def test_cancel_records_who_and_why_and_bumps_the_version():
    a, by = appointment(), uuid4()
    a.cancel("  Feeling better ", by)
    assert (a.status, a.cancellation_reason, a.cancelled_by, a.version) == (
        S.CANCELLED,
        "Feeling better",
        by,
        2,
    )
    with pytest.raises(AppointmentCancellationError):
        a.cancel(None, by)


def test_visit_lifecycle():
    a = appointment()
    with pytest.raises(AppointmentCheckInError):
        a.check_in(at(7, 59))  # check-in opens two hours before
    a.check_in(at(9, 55))
    assert (a.status, a.checked_in_at) == (S.CHECKED_IN, at(9, 55))
    with pytest.raises(AppointmentReschedulingError):
        a.reschedule(at(11), at(11, 30))
    a.complete()
    assert (a.status, a.version) == (S.COMPLETED, 3)
    with pytest.raises(InvalidAppointmentTransitionError):
        a.complete()


def test_only_checked_in_visits_can_be_completed():
    with pytest.raises(InvalidAppointmentTransitionError):
        appointment().complete()


def test_no_show_only_once_the_appointment_started():
    a = appointment()
    with pytest.raises(NoShowError):
        a.mark_no_show(at(9, 59))
    a.mark_no_show(at(10, 1))
    assert a.status == S.NO_SHOW


def test_reschedule_keeps_the_status_and_needs_a_new_time():
    a = appointment()
    with pytest.raises(AppointmentReschedulingError):
        a.reschedule(at(10), at(10, 30))
    a.reschedule(at(14), at(14, 30))
    assert (a.start_at, a.status, a.version) == (at(14), S.CONFIRMED, 2)


def test_late_patients_lose_the_appointment_after_20_percent_of_the_slot():
    a = appointment()  # 10:00-10:30: deadline 10:06
    assert not a.cancel_if_late(at(10, 6))
    assert a.cancel_if_late(at(10, 7))
    assert (a.status, a.cancellation_reason) == (S.AUTO_CANCELLED_LATE, "Patient late")
    assert not a.cancel_if_late(at(10, 8))  # nothing more to do


def test_checked_in_patients_are_never_late():
    a = appointment()
    a.check_in(at(9, 50))
    assert not a.cancel_if_late(at(11))


def test_unfinished_visits_expire_after_the_grace_period():
    a = appointment()
    a.check_in(at(9, 50))
    grace = timedelta(hours=4)
    assert not a.expire_if_unfinished(at(14, 30), grace)
    assert a.expire_if_unfinished(at(14, 31), grace)
    assert a.status == S.EXPIRED


def test_absence_cancels_once():
    a, absence = appointment(), uuid4()
    assert a.cancel_for_absence(absence)
    assert (a.status, a.absence_id) == (S.CANCELLED_DOCTOR_ABSENT, absence)
    assert not a.cancel_for_absence(absence)


def test_reconstitute_restores_status_and_version():
    a = appointment()
    fields = {
        k: getattr(a, k)
        for k in (
            "id",
            "patient_id",
            "doctor_id",
            "facility_id",
            "start_at",
            "end_at",
            "price",
        )
    }
    b = Appointment.reconstitute(status=S.CHECKED_IN, version=4, **fields)
    assert (b.status, b.version) == (S.CHECKED_IN, 4)
    with pytest.raises(ValueError):
        Appointment.reconstitute(status="CHECKED_IN", version=4, **fields)  # type: ignore[arg-type]
