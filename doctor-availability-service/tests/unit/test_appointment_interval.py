from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.value_objects.appointment_interval import AppointmentInterval


def test_creates_valid_appointment_interval() -> None:
    start_at = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    end_at = start_at + timedelta(minutes=30)

    appointment = AppointmentInterval(
        appointment_id=uuid4(),
        start_at=start_at,
        end_at=end_at,
    )

    assert appointment.start_at == start_at
    assert appointment.end_at == end_at


def test_rejects_naive_start_datetime() -> None:
    start_at = datetime(2026, 12, 7, 9, 0)
    end_at = datetime(2026, 12, 7, 9, 30, tzinfo=UTC)

    with pytest.raises(ValueError, match="start_at must be timezone-aware"):
        AppointmentInterval(uuid4(), start_at, end_at)


def test_rejects_naive_end_datetime() -> None:
    start_at = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    end_at = datetime(2026, 12, 7, 9, 30)

    with pytest.raises(ValueError, match="end_at must be timezone-aware"):
        AppointmentInterval(uuid4(), start_at, end_at)


def test_rejects_end_equal_to_start() -> None:
    start_at = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)

    with pytest.raises(ValueError, match="end_at must be after start_at"):
        AppointmentInterval(uuid4(), start_at, start_at)


def test_rejects_end_before_start() -> None:
    start_at = datetime(2026, 12, 7, 9, 30, tzinfo=UTC)
    end_at = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)

    with pytest.raises(ValueError, match="end_at must be after start_at"):
        AppointmentInterval(uuid4(), start_at, end_at)


def test_appointment_interval_is_immutable() -> None:
    start_at = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    end_at = datetime(2026, 12, 7, 9, 30, tzinfo=UTC)
    appointment = AppointmentInterval(uuid4(), start_at, end_at)

    with pytest.raises(FrozenInstanceError):
        appointment.start_at = end_at  # type: ignore[misc]
