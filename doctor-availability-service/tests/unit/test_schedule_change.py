from datetime import UTC, datetime

import pytest

from app.application.dto.schedule_change import ScheduleChangeContext


def test_accepts_valid_schedule_change_context() -> None:
    effective_from = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)

    context = ScheduleChangeContext(
        effective_from=effective_from,
        doctor_timezone="Europe/Paris",
    )

    assert context.effective_from == effective_from
    assert context.doctor_timezone == "Europe/Paris"


def test_rejects_naive_effective_from() -> None:
    with pytest.raises(ValueError, match="effective_from must be timezone-aware"):
        ScheduleChangeContext(
            effective_from=datetime(2026, 12, 7, 9, 0),
            doctor_timezone="Europe/Paris",
        )


def test_rejects_unknown_timezone() -> None:
    with pytest.raises(ValueError, match="unknown doctor timezone"):
        ScheduleChangeContext(
            effective_from=datetime(2026, 12, 7, 9, 0, tzinfo=UTC),
            doctor_timezone="Invalid/Timezone",
        )


def test_schedule_change_context_is_immutable() -> None:
    context = ScheduleChangeContext(
        effective_from=datetime(2026, 12, 7, 9, 0, tzinfo=UTC),
        doctor_timezone="Europe/Paris",
    )

    with pytest.raises(AttributeError):
        context.doctor_timezone = "Europe/London"  # type: ignore[misc]
