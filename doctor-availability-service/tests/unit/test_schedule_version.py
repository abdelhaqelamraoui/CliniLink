from datetime import UTC, datetime, time
from uuid import uuid4

import pytest

from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.schedule_version import ScheduleVersion


@pytest.fixture
def valid_schedule_version():
    doctor_id = uuid4()
    rule = Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )

    return ScheduleVersion(
        id=uuid4(),
        doctor_id=doctor_id,
        effective_from=datetime(2027, 1, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        rules=(rule,),
    )


def test_creates_valid_schedule_version(valid_schedule_version):
    version = valid_schedule_version

    assert version.doctor_id is not None
    assert version.effective_from == datetime(2027, 1, 1, tzinfo=UTC)
    assert version.doctor_timezone == "Europe/Paris"
    assert len(version.rules) == 1


def test_accepts_empty_schedule(valid_schedule_version):
    version = valid_schedule_version

    empty_version = ScheduleVersion(
        id=uuid4(),
        doctor_id=version.doctor_id,
        effective_from=datetime(2027, 2, 1, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        rules=(),
    )

    assert empty_version.rules == ()


def test_rejects_naive_effective_from(valid_schedule_version):
    version = valid_schedule_version

    with pytest.raises(ValueError, match="timezone-aware"):
        ScheduleVersion(
            id=uuid4(),
            doctor_id=version.doctor_id,
            effective_from=datetime(2027, 1, 1),
            doctor_timezone="Europe/Paris",
            rules=version.rules,
        )


def test_rejects_unknown_timezone(valid_schedule_version):
    version = valid_schedule_version

    with pytest.raises(ValueError, match="unknown doctor timezone"):
        ScheduleVersion(
            id=uuid4(),
            doctor_id=version.doctor_id,
            effective_from=version.effective_from,
            doctor_timezone="Invalid/Timezone",
            rules=version.rules,
        )


def test_rejects_duplicate_rule_ids(valid_schedule_version):
    version = valid_schedule_version
    duplicate_rules = (version.rules[0], version.rules[0])

    with pytest.raises(ValueError, match="rule IDs must be unique"):
        ScheduleVersion(
            id=uuid4(),
            doctor_id=version.doctor_id,
            effective_from=version.effective_from,
            doctor_timezone=version.doctor_timezone,
            rules=duplicate_rules,
        )


def test_schedule_version_is_immutable(valid_schedule_version):
    with pytest.raises(AttributeError):
        valid_schedule_version.doctor_timezone = "Europe/London"
