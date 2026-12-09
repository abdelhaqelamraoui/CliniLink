from datetime import UTC, datetime, time
from uuid import uuid4

import pytest

from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.services.availability_conflict_detector import (
    AvailabilityConflictDetector,
)
from app.domain.value_objects.appointment_interval import AppointmentInterval

DOCTOR_ID = uuid4()


def make_rule(
    day: DayOfWeek = DayOfWeek.MONDAY,
    start: time = time(9, 0),
    end: time = time(17, 0),
) -> Availability:
    return Availability(
        id=uuid4(),
        day=day,
        start_time=start,
        end_time=end,
        slot_duration=30,
    )


def make_appointment(
    start: datetime,
    end: datetime,
) -> AppointmentInterval:
    return AppointmentInterval(
        appointment_id=uuid4(),
        start_at=start,
        end_at=end,
    )


def test_appointment_fully_inside_working_hours_is_not_a_conflict() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
        datetime(2027, 1, 18, 10, 0, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule()],
        "Europe/Paris",
    )

    assert conflicts == ()


def test_appointment_outside_working_hours_is_a_conflict() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 18, 7, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 7, 30, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule()],
        "Europe/Paris",
    )

    assert conflicts == (appointment,)


def test_appointment_ending_after_working_hours_is_a_conflict() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 18, 15, 45, tzinfo=UTC),
        datetime(2027, 1, 18, 16, 15, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule()],
        "Europe/Paris",
    )

    assert conflicts == (appointment,)


def test_appointment_is_checked_using_doctor_local_timezone() -> None:
    detector = AvailabilityConflictDetector()
    # 08:00 UTC is 09:00 in Paris during January.
    appointment = make_appointment(
        datetime(2027, 1, 18, 8, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 8, 30, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule()],
        "Europe/Paris",
    )

    assert conflicts == ()


def test_appointment_after_daylight_saving_transition_uses_local_time() -> None:
    detector = AvailabilityConflictDetector()
    # On 29 March 2027, Paris is UTC+2.
    # 07:00 UTC is therefore 09:00 local time.
    appointment = make_appointment(
        datetime(2027, 3, 29, 7, 0, tzinfo=UTC),
        datetime(2027, 3, 29, 7, 30, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule()],
        "Europe/Paris",
    )

    assert conflicts == ()


def test_appointment_crossing_local_midnight_is_a_conflict() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 18, 22, 30, tzinfo=UTC),
        datetime(2027, 1, 18, 23, 30, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule()],
        "Europe/Paris",
    )

    assert conflicts == (appointment,)


def test_unknown_doctor_timezone_is_rejected() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 18, 8, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 8, 30, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="unknown doctor timezone"):
        detector.find_conflicts(
            (appointment,),
            [make_rule()],
            "Invalid/Timezone",
        )


def test_appointment_on_a_day_without_a_rule_is_a_conflict() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 19, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 19, 9, 30, tzinfo=UTC),
    )

    conflicts = detector.find_conflicts(
        (appointment,),
        [make_rule(day=DayOfWeek.MONDAY)],
        "Europe/Paris",
    )

    assert conflicts == (appointment,)


def test_appointment_can_fit_one_of_multiple_rules() -> None:
    detector = AvailabilityConflictDetector()
    appointment = make_appointment(
        datetime(2027, 1, 18, 12, 30, tzinfo=UTC),
        datetime(2027, 1, 18, 13, 0, tzinfo=UTC),
    )

    rules = [
        make_rule(start=time(9, 0), end=time(12, 0)),
        make_rule(start=time(14, 0), end=time(17, 0)),
    ]

    conflicts = detector.find_conflicts(
        (appointment,),
        rules,
        "Europe/Paris",
    )

    assert conflicts == (appointment,)
