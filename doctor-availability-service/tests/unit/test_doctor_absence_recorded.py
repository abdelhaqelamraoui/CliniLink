from datetime import datetime
from uuid import uuid4

import pytest

from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded


def test_doctor_absence_recorded_stores_all_event_fields() -> None:
    doctor_id = uuid4()
    absence_id = uuid4()
    start_date = datetime(2026, 12, 10, 9, 0)
    end_date = datetime(2026, 12, 12, 17, 0)

    event = DoctorAbsenceRecorded(
        doctor_id=doctor_id,
        absence_id=absence_id,
        start_date=start_date,
        end_date=end_date,
        reason="Annual leave",
    )

    assert event.doctor_id == doctor_id
    assert event.absence_id == absence_id
    assert event.start_date == start_date
    assert event.end_date == end_date
    assert event.reason == "Annual leave"


def test_doctor_absence_recorded_is_immutable() -> None:
    event = DoctorAbsenceRecorded(
        doctor_id=uuid4(),
        absence_id=uuid4(),
        start_date=datetime(2026, 12, 10, 9, 0),
        end_date=datetime(2026, 12, 12, 17, 0),
        reason="Annual leave",
    )

    with pytest.raises(AttributeError):
        event.reason = "Other reason"  # type: ignore[misc]


def test_doctor_absence_recorded_rejects_invalid_period() -> None:
    with pytest.raises(ValueError, match="end_date must be after start_date"):
        DoctorAbsenceRecorded(
            doctor_id=uuid4(),
            absence_id=uuid4(),
            start_date=datetime(2026, 12, 12, 17, 0),
            end_date=datetime(2026, 12, 10, 9, 0),
            reason="Annual leave",
        )


def test_doctor_absence_recorded_rejects_equal_dates() -> None:
    same_date = datetime(2026, 12, 10, 9, 0)

    with pytest.raises(ValueError, match="end_date must be after start_date"):
        DoctorAbsenceRecorded(
            doctor_id=uuid4(),
            absence_id=uuid4(),
            start_date=same_date,
            end_date=same_date,
            reason="Annual leave",
        )
