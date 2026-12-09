
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.application.dto.affected_period import AffectedPeriod
from app.application.dto.availability_change_request import (
    AvailabilityChangeRequest,
)
from app.application.dto.availability_change_result import (
    AvailabilityChangeResult,
)


def test_affected_period_accepts_valid_timezone_aware_times():
    start = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=2)

    period = AffectedPeriod(start_at=start, end_at=end)

    assert period.start_at == start
    assert period.end_at == end


def test_affected_period_rejects_naive_datetime():
    start = datetime(2027, 3, 10, 9, 0)
    end = datetime(2027, 3, 10, 11, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        AffectedPeriod(start_at=start, end_at=end)


def test_affected_period_rejects_invalid_time_range():
    start = datetime(2027, 3, 10, 11, 0, tzinfo=timezone.utc)
    end = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="before its end"):
        AffectedPeriod(start_at=start, end_at=end)


def test_availability_change_request_accepts_valid_data():
    start = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)
    end = datetime(2027, 3, 10, 11, 0, tzinfo=timezone.utc)
    period = AffectedPeriod(start_at=start, end_at=end)

    request = AvailabilityChangeRequest(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        affected_periods=(period,),
    )

    assert len(request.affected_periods) == 1
    assert request.affected_periods[0] == period


def test_availability_change_request_rejects_empty_periods():
    with pytest.raises(ValueError, match="At least one"):
        AvailabilityChangeRequest(
            operation_id=uuid4(),
            doctor_id=uuid4(),
            affected_periods=(),
        )


def test_availability_change_request_converts_list_to_tuple():
    start = datetime(2027, 3, 10, 9, 0, tzinfo=timezone.utc)
    end = datetime(2027, 3, 10, 11, 0, tzinfo=timezone.utc)
    period = AffectedPeriod(start_at=start, end_at=end)

    request = AvailabilityChangeRequest(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        affected_periods=[period],
    )

    assert isinstance(request.affected_periods, tuple)


def test_availability_change_result_accepts_success():
    appointment_id = uuid4()

    result = AvailabilityChangeResult(
        operation_id=uuid4(),
        success=True,
        cancelled_appointment_ids=(appointment_id,),
    )

    assert result.success is True
    assert result.cancelled_appointment_ids == (appointment_id,)
    assert result.failure_reason is None


def test_availability_change_result_accepts_failure():
    result = AvailabilityChangeResult(
        operation_id=uuid4(),
        success=False,
        failure_reason="Appointment processing failed",
    )

    assert result.success is False
    assert result.failure_reason == "Appointment processing failed"


def test_availability_change_result_rejects_failure_without_reason():
    with pytest.raises(ValueError, match="failure reason"):
        AvailabilityChangeResult(
            operation_id=uuid4(),
            success=False,
        )


def test_availability_change_result_rejects_failure_reason_on_success():
    with pytest.raises(ValueError, match="successful result"):
        AvailabilityChangeResult(
            operation_id=uuid4(),
            success=True,
            failure_reason="Unexpected error",
        )


def test_availability_change_result_rejects_duplicate_appointment_ids():
    appointment_id = uuid4()

    with pytest.raises(ValueError, match="must be unique"):
        AvailabilityChangeResult(
            operation_id=uuid4(),
            success=True,
            cancelled_appointment_ids=(appointment_id, appointment_id),
        )
