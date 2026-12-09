from datetime import date, datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.domain.entities.absence import Absence
from app.domain.entities.availability import WorkingDay, full_week
from app.domain.services.slots import (
    Booking,
    Refusal,
    check_slot,
    compute_slots,
    outside_hours,
)

PARIS = ZoneInfo("Europe/Paris")
MONDAY = date(2030, 1, 7)
WEEK = full_week(
    [WorkingDay(1, True, time(9), time(11)), WorkingDay(2, True, time(9), time(10))]
)
NOW = datetime(2030, 1, 6, 12, 0, tzinfo=PARIS)  # the Sunday before


def slots(**kw):
    args = dict(
        week=WEEK,
        absences=[],
        bookings=[],
        first_day=MONDAY,
        days=2,
        slot_minutes=30,
        now=NOW,
        tz=PARIS,
    )
    return compute_slots(**(args | kw))


def test_slots_follow_working_hours_and_slot_length():
    out = slots()
    assert [s.start.strftime("%a %H:%M") for s in out] == [
        "Mon 09:00",
        "Mon 09:30",
        "Mon 10:00",
        "Mon 10:30",
        "Tue 09:00",
        "Tue 09:30",
    ]
    assert out[0].start.utcoffset().total_seconds() == 3600  # clinic-local, winter
    assert all(s.available for s in out)


def test_a_booking_makes_the_overlapping_slot_unavailable():
    out = slots(bookings=[Booking(MONDAY, time(9, 30), time(10))])
    assert [s.available for s in out[:3]] == [True, False, True]


def test_absent_days_and_past_slots_are_not_offered():
    absent = Absence(uuid4(), MONDAY, MONDAY, "Conference")
    assert {s.start.date() for s in slots(absences=[absent])} == {date(2030, 1, 8)}
    later = datetime(2030, 1, 7, 10, 0, tzinfo=PARIS)
    assert [s.start.strftime("%H:%M") for s in slots(now=later, days=1)] == ["10:30"]


def check(start: time, **kw):
    args = dict(
        active=True,
        week=WEEK,
        absences=[],
        day=MONDAY,
        start=start,
        slot_minutes=30,
        now=NOW,
        tz=PARIS,
    )
    return check_slot(**(args | kw))


def test_check_slot():
    assert check(time(10, 30)) is None
    assert check(time(9, 15)) is Refusal.OUTSIDE_WORKING_HOURS  # not on the slot grid
    assert check(time(11)) is Refusal.OUTSIDE_WORKING_HOURS
    assert (
        check(time(9), day=date(2030, 1, 9)) is Refusal.OUTSIDE_WORKING_HOURS
    )  # Wednesday: off
    assert check(time(9), active=False) is Refusal.DOCTOR_INACTIVE
    assert (
        check(time(9), absences=[Absence(uuid4(), MONDAY, MONDAY, "x")])
        is Refusal.DOCTOR_ABSENT
    )
    assert (
        check(time(9), now=datetime(2030, 1, 7, 9, 0, tzinfo=PARIS))
        is Refusal.IN_THE_PAST
    )


def test_bookings_outside_new_hours():
    inside, outside = (
        Booking(MONDAY, time(9), time(9, 30)),
        Booking(MONDAY, time(10, 30), time(11)),
    )
    shorter = full_week([WorkingDay(1, True, time(9), time(10))])
    assert outside_hours(shorter, [inside, outside]) == [outside]
