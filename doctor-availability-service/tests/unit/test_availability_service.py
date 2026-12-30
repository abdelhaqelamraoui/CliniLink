from datetime import UTC, datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.application.ports.absence_repository import AbsenceRepository
from app.application.ports.availability_repository import AvailabilityRepository
from app.application.ports.pending_schedule_change_repository import (
    PendingScheduleChangeRepository,
)
from app.application.services.availability_service import AvailabilityService
from app.domain.entities.absence import Absence
from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.pending_schedule_change import PendingScheduleChange
from app.domain.entities.schedule_version import ScheduleVersion


class FakePendingScheduleChangeRepository(PendingScheduleChangeRepository):
    def __init__(self):
        self.changes = {}

    def get_by_operation_id(self, operation_id):
        return next(
            (
                change
                for change in self.changes.values()
                if change.operation_id == operation_id
            ),
            None,
        )

    def get_pending_by_doctor(self, doctor_id):
        return self.changes.get(doctor_id)

    def save(self, change, *, commit=True):
        self.changes[change.doctor_id] = change

    def update(self, change, *, commit=True):
        self.changes[change.doctor_id] = change

    def activate(self, change, version):
        self.changes[change.doctor_id] = change


class FakeAvailabilityRepository(AvailabilityRepository):
    def __init__(self):
        self.versions = {}

    def get_by_id(self, doctor_id, availability_id):
        return None

    def list_by_doctor(self, doctor_id):
        return []

    def save(self, doctor_id, availability):
        raise NotImplementedError

    def get_schedule_for(self, doctor_id, at):
        eligible = [
            version
            for version in self.versions.get(doctor_id, [])
            if version.effective_from <= at
        ]
        if not eligible:
            return None
        return max(eligible, key=lambda version: version.effective_from)

    def list_versions(self, doctor_id):
        return list(self.versions.get(doctor_id, []))

    def activate_version(self, version):
        self.versions.setdefault(version.doctor_id, []).append(version)

class FakeAbsenceRepository(AbsenceRepository):
    def __init__(self):
        self.absences = {}

    def get_by_id(self, doctor_id, absence_id):
        return None

    def list_by_doctor(self, doctor_id):
        return list(self.absences.get(doctor_id, []))

    def save(self, doctor_id, absence):
        self.absences.setdefault(doctor_id, []).append(absence)

    def record_with_event(self, doctor_id, absence, event, correlation_id):
        self.save(doctor_id, absence)


@pytest.fixture
def setup_service():
    doctor_id = uuid4()
    availability_repository = FakeAvailabilityRepository()
    absence_repository = FakeAbsenceRepository()
    pending_repository = FakePendingScheduleChangeRepository()

    service = AvailabilityService(
        availability_repository=availability_repository,
        absence_repository=absence_repository,
        pending_schedule_change_repository=pending_repository,
    )

    return {
        "doctor_id": doctor_id,
        "availability_repository": availability_repository,
        "absence_repository": absence_repository,
        "pending_repository": pending_repository,
        "service": service,
    }


def make_rule(start=time(9, 0), end=time(17, 0)):
    return Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=start,
        end_time=end,
        slot_duration=30,
    )


def make_schedule(doctor_id, rules, effective_from=None):
    return ScheduleVersion(
        id=uuid4(),
        doctor_id=doctor_id,
        effective_from=effective_from or datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        rules=tuple(rules),
    )


def test_is_available_returns_true_inside_working_hours(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]
    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [make_rule()])
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 10, 0, tzinfo=UTC),
    )

    assert result is True


def test_is_available_returns_false_outside_working_hours(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]
    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [make_rule()])
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 16, 30, tzinfo=UTC),
        datetime(2027, 1, 18, 17, 30, tzinfo=UTC),
    )

    assert result is False


def test_is_available_returns_false_when_no_schedule_exists(setup_service):
    context = setup_service

    result = context["service"].is_available(
        context["doctor_id"],
        datetime(2027, 1, 18, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 10, 0, tzinfo=UTC),
    )

    assert result is False


def test_is_available_returns_false_when_interval_overlaps_absence(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]
    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [make_rule()])
    )
    context["absence_repository"].save(
        doctor_id,
        Absence(
            id=uuid4(),
            start_date=datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
            end_date=datetime(2027, 1, 18, 10, 30, tzinfo=UTC),
            reason="Annual leave",
        ),
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 10, 0, tzinfo=UTC),
    )

    assert result is False


def test_is_available_returns_false_on_day_without_working_rule(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]
    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [make_rule()])
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 19, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 19, 10, 0, tzinfo=UTC),
    )

    assert result is False


def test_pending_change_blocks_time_removed_from_proposed_schedule(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]

    current_rule = make_rule(time(9, 0), time(17, 0))
    proposed_rule = make_rule(time(10, 0), time(17, 0))

    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [current_rule])
    )
    context["pending_repository"].save(
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=doctor_id,
            effective_from=datetime(2027, 1, 18, 0, 0, tzinfo=UTC),
            doctor_timezone="Europe/Paris",
            proposed_rules=(proposed_rule,),
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 8, 30, tzinfo=UTC),
        datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
    )

    assert result is False


def test_pending_change_keeps_time_allowed_by_both_schedules_available(
    setup_service,
):
    context = setup_service
    doctor_id = context["doctor_id"]

    current_rule = make_rule(time(9, 0), time(17, 0))
    proposed_rule = make_rule(time(10, 0), time(17, 0))

    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [current_rule])
    )
    context["pending_repository"].save(
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=doctor_id,
            effective_from=datetime(2027, 1, 18, 0, 0, tzinfo=UTC),
            doctor_timezone="Europe/Paris",
            proposed_rules=(proposed_rule,),
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 10, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 11, 0, tzinfo=UTC),
    )

    assert result is True


def test_is_available_rejects_naive_datetime(setup_service):
    context = setup_service

    with pytest.raises(ValueError, match="timezone-aware"):
        context["service"].is_available(
            context["doctor_id"],
            datetime(2027, 1, 18, 9, 0),
            datetime(2027, 1, 18, 10, 0, tzinfo=UTC),
        )


def test_pending_change_keeps_old_schedule_before_effective_from(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]

    current_rule = make_rule(time(9, 0), time(17, 0))
    proposed_rule = make_rule(time(10, 0), time(17, 0))
    effective_from = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)

    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [current_rule])
    )
    context["pending_repository"].save(
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=doctor_id,
            effective_from=effective_from,
            doctor_timezone="Europe/Paris",
            proposed_rules=(proposed_rule,),
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 8, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 8, 30, tzinfo=UTC),
    )

    assert result is True


def test_pending_change_blocks_removed_time_after_effective_from(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]

    current_rule = make_rule(time(9, 0), time(17, 0))
    proposed_rule = make_rule(time(11, 0), time(17, 0))
    effective_from = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)

    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [current_rule])
    )
    context["pending_repository"].save(
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=doctor_id,
            effective_from=effective_from,
            doctor_timezone="Europe/Paris",
            proposed_rules=(proposed_rule,),
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
    )

    assert result is False


def test_pending_change_checks_each_side_of_effective_from(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]

    current_rule = make_rule(time(9, 0), time(17, 0))
    proposed_rule = make_rule(time(10, 0), time(17, 0))
    effective_from = datetime(2027, 1, 18, 9, 0, tzinfo=UTC)

    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [current_rule])
    )
    context["pending_repository"].save(
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=doctor_id,
            effective_from=effective_from,
            doctor_timezone="Europe/Paris",
            proposed_rules=(proposed_rule,),
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 8, 30, tzinfo=UTC),
        datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
    )

    assert result is True


def test_is_available_accepts_chronological_interval_during_dst_fallback(
    setup_service,
):
    context = setup_service
    timezone = ZoneInfo("Europe/Paris")

    start_at = datetime(2026, 10, 25, 2, 30, tzinfo=timezone, fold=0)
    end_at = datetime(2026, 10, 25, 2, 15, tzinfo=timezone, fold=1)

    result = context["service"].is_available(
        context["doctor_id"],
        start_at,
        end_at,
    )

    assert result is False


def test_is_available_rejects_reverse_chronological_interval_during_dst_fallback(
    setup_service,
):
    context = setup_service
    timezone = ZoneInfo("Europe/Paris")

    start_at = datetime(2026, 10, 25, 2, 15, tzinfo=timezone, fold=1)
    end_at = datetime(2026, 10, 25, 2, 30, tzinfo=timezone, fold=0)

    with pytest.raises(ValueError, match="end_at must be after start_at"):
        context["service"].is_available(
            context["doctor_id"],
            start_at,
            end_at,
        )


def test_is_available_checks_schedule_version_when_interval_crosses_effective_date(
    setup_service,
):
    context = setup_service
    doctor_id = context["doctor_id"]

    context["availability_repository"].activate_version(
        make_schedule(
            doctor_id,
            [make_rule(time(9, 0), time(17, 0))],
            effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        )
    )
    context["availability_repository"].activate_version(
        make_schedule(
            doctor_id,
            [make_rule(time(11, 0), time(17, 0))],
            effective_from=datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 9, 0, tzinfo=UTC),
        datetime(2027, 1, 18, 10, 30, tzinfo=UTC),
    )

    assert result is False


def test_is_available_rejects_interval_crossing_local_midnight(
    setup_service,
):
    context = setup_service
    doctor_id = context["doctor_id"]

    monday_rule = make_rule(time(9, 0), time(17, 0))
    tuesday_rule = Availability(
        id=uuid4(),
        day=DayOfWeek.TUESDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )

    context["availability_repository"].activate_version(
        make_schedule(
            doctor_id,
            [monday_rule, tuesday_rule],
        )
    )

    result = context["service"].is_available(
        doctor_id,
        datetime(2027, 1, 18, 16, 0, tzinfo=UTC),
        datetime(2027, 1, 19, 10, 0, tzinfo=UTC),
    )

    assert result is False



def test_get_available_slots_returns_expected_half_hour_slots(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]
    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [make_rule()])
    )

    slots = context["service"].get_available_slots(
        doctor_id,
        datetime(2027, 1, 18).date(),
        datetime(2027, 1, 18).date(),
    )

    paris = ZoneInfo("Europe/Paris")
    assert len(slots) == 16
    assert slots[0] == (
        datetime(2027, 1, 18, 9, 0, tzinfo=paris),
        datetime(2027, 1, 18, 9, 30, tzinfo=paris),
    )
    assert slots[-1] == (
        datetime(2027, 1, 18, 16, 30, tzinfo=paris),
        datetime(2027, 1, 18, 17, 0, tzinfo=paris),
    )


def test_get_available_slots_excludes_slots_overlapping_absence(setup_service):
    context = setup_service
    doctor_id = context["doctor_id"]
    context["availability_repository"].activate_version(
        make_schedule(doctor_id, [make_rule()])
    )
    context["absence_repository"].save(
        doctor_id,
        Absence(
            id=uuid4(),
            start_date=datetime(2027, 1, 18, 9, 30, tzinfo=UTC),
            end_date=datetime(2027, 1, 18, 10, 30, tzinfo=UTC),
            reason="Annual leave",
        ),
    )

    slots = context["service"].get_available_slots(
        doctor_id,
        datetime(2027, 1, 18).date(),
        datetime(2027, 1, 18).date(),
    )

    slot_starts = [start.hour * 60 + start.minute for start, _ in slots]
    assert 10 * 60 + 30 not in slot_starts
    assert 11 * 60 not in slot_starts
    assert len(slots) == 14


def test_get_available_slots_returns_empty_when_no_schedule_exists(setup_service):
    context = setup_service

    slots = context["service"].get_available_slots(
        context["doctor_id"],
        datetime(2027, 1, 18).date(),
        datetime(2027, 1, 18).date(),
    )

    assert slots == []


def test_get_available_slots_rejects_reversed_date_range(setup_service):
    context = setup_service

    with pytest.raises(
        ValueError,
        match="start_date must be on or before end_date",
    ):
        context["service"].get_available_slots(
            context["doctor_id"],
            datetime(2027, 1, 19).date(),
            datetime(2027, 1, 18).date(),
        )
