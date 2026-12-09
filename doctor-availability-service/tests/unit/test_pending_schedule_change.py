from datetime import UTC, datetime, time
from uuid import uuid4

import pytest

from app.domain.entities.availability import Availability, DayOfWeek
from app.domain.entities.pending_schedule_change import (
    PendingScheduleChange,
    ScheduleChangeStatus,
)


def make_availability() -> Availability:
    return Availability(
        id=uuid4(),
        day=DayOfWeek.MONDAY,
        start_time=time(9, 0),
        end_time=time(17, 0),
        slot_duration=30,
    )


def make_pending_change(
    proposed_rules: tuple[Availability, ...] | None = None,
) -> PendingScheduleChange:
    return PendingScheduleChange(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        effective_from=datetime(2027, 1, 1, 0, 0, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
        proposed_rules=(
            proposed_rules if proposed_rules is not None else (make_availability(),)
        ),
    )


def test_creates_pending_schedule_change() -> None:
    change = make_pending_change()

    assert change.status == ScheduleChangeStatus.PENDING
    assert change.doctor_timezone == "Europe/Paris"
    assert len(change.proposed_rules) == 1


def test_rejects_naive_effective_from() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=uuid4(),
            effective_from=datetime(2027, 1, 1),
            doctor_timezone="Europe/Paris",
            proposed_rules=(),
        )


def test_rejects_unknown_timezone() -> None:
    with pytest.raises(ValueError, match="unknown doctor timezone"):
        PendingScheduleChange(
            operation_id=uuid4(),
            doctor_id=uuid4(),
            effective_from=datetime(2027, 1, 1, tzinfo=UTC),
            doctor_timezone="Invalid/Timezone",
            proposed_rules=(),
        )


def test_rejects_duplicate_availability_rule_ids() -> None:
    rule = make_availability()
    duplicate_rule = Availability(
        id=rule.id,
        day=DayOfWeek.TUESDAY,
        start_time=time(10, 0),
        end_time=time(16, 0),
        slot_duration=30,
    )

    with pytest.raises(ValueError, match="IDs must be unique"):
        make_pending_change((rule, duplicate_rule))


def test_marks_conflicts_as_resolved() -> None:
    change = make_pending_change()

    change.mark_conflicts_resolved()

    assert change.status == ScheduleChangeStatus.CONFLICTS_RESOLVED


def test_activates_after_conflicts_are_resolved() -> None:
    change = make_pending_change()

    change.mark_conflicts_resolved()
    change.activate()

    assert change.status == ScheduleChangeStatus.ACTIVATED


def test_cannot_activate_before_conflicts_are_resolved() -> None:
    change = make_pending_change()

    with pytest.raises(ValueError, match="after conflicts are resolved"):
        change.activate()


def test_cannot_resolve_conflicts_twice() -> None:
    change = make_pending_change()
    change.mark_conflicts_resolved()

    with pytest.raises(ValueError, match="only be resolved from PENDING"):
        change.mark_conflicts_resolved()


def test_cannot_activate_twice() -> None:
    change = make_pending_change()
    change.mark_conflicts_resolved()
    change.activate()

    with pytest.raises(ValueError, match="after conflicts are resolved"):
        change.activate()
