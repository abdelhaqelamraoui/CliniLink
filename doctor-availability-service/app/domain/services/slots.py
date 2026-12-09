"""Slot arithmetic: pure functions, no database.

A doctor's day is cut into slots of ``slot_minutes`` from the start of the working
day. A slot is offered when it is inside the working hours, not on an absence day, in
the future, and not overlapping a booked appointment.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.domain.entities.absence import Absence
from app.domain.entities.availability import WorkingDay


@dataclass(frozen=True, slots=True)
class Slot:
    start: datetime  # aware, clinic time zone
    end: datetime
    available: bool


@dataclass(frozen=True, slots=True)
class Booking:
    day: date
    start: time
    end: time


class Refusal(StrEnum):
    DOCTOR_INACTIVE = "DOCTOR_INACTIVE"
    OUTSIDE_WORKING_HOURS = "OUTSIDE_WORKING_HOURS"
    DOCTOR_ABSENT = "DOCTOR_ABSENT"
    IN_THE_PAST = "IN_THE_PAST"


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _plus(t: time, minutes: int) -> time:
    total = _minutes(t) + minutes
    return time(total // 60, total % 60)


def day_slots(day: WorkingDay, slot_minutes: int) -> list[tuple[time, time]]:
    if not day.enabled:
        return []
    out = []
    start = _minutes(day.start)
    while start + slot_minutes <= _minutes(day.end):
        out.append(
            (
                time(start // 60, start % 60),
                _plus(time(start // 60, start % 60), slot_minutes),
            )
        )
        start += slot_minutes
    return out


def _booked(day: date, start: time, end: time, bookings: Iterable[Booking]) -> bool:
    return any(b.day == day and b.start < end and start < b.end for b in bookings)


def compute_slots(
    *,
    week: list[WorkingDay],
    absences: list[Absence],
    bookings: list[Booking],
    first_day: date,
    days: int,
    slot_minutes: int,
    now: datetime,
    tz: ZoneInfo,
) -> list[Slot]:
    by_weekday = {d.weekday: d for d in week}
    out: list[Slot] = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        working = by_weekday.get(day.isoweekday())
        if working is None or any(a.covers(day) for a in absences):
            continue
        for start, end in day_slots(working, slot_minutes):
            begins = datetime.combine(day, start, tzinfo=tz)
            if begins <= now:
                continue
            out.append(
                Slot(
                    begins,
                    datetime.combine(day, end, tzinfo=tz),
                    not _booked(day, start, end, bookings),
                )
            )
    return out


def check_slot(
    *,
    active: bool,
    week: list[WorkingDay],
    absences: list[Absence],
    day: date,
    start: time,
    slot_minutes: int,
    now: datetime,
    tz: ZoneInfo,
) -> Refusal | None:
    """Why this slot cannot be booked, or None. Whether someone already booked it is
    appointment-service's business: it owns the appointments."""
    if not active:
        return Refusal.DOCTOR_INACTIVE
    working = next((d for d in week if d.weekday == day.isoweekday()), None)
    if working is None or (start, _plus(start, slot_minutes)) not in day_slots(
        working, slot_minutes
    ):
        return Refusal.OUTSIDE_WORKING_HOURS
    if any(a.covers(day) for a in absences):
        return Refusal.DOCTOR_ABSENT
    if datetime.combine(day, start, tzinfo=tz) <= now:
        return Refusal.IN_THE_PAST
    return None


def outside_hours(week: list[WorkingDay], bookings: list[Booking]) -> list[Booking]:
    """The bookings that the given weekly hours would no longer contain."""
    by_weekday = {d.weekday: d for d in week}
    return [
        b
        for b in bookings
        if not (d := by_weekday.get(b.day.isoweekday()))
        or not d.contains(b.start, b.end)
    ]
