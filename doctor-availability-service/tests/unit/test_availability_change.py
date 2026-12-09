from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.application.dto.availability_change import (
    AppointmentCancellationOutcome,
    AvailabilityChangeRequest,
    AvailabilityChangeResult,
    ReservedAppointment,
    ReservedAppointmentsPage,
    ReservedAppointmentsRequest,
)

DOCTOR_ID = uuid4()
APPOINTMENT_ID = uuid4()
OPERATION_ID = uuid4()

START_AT = datetime(2027, 1, 15, 9, 0, tzinfo=UTC)
END_AT = START_AT + timedelta(minutes=30)


def test_reserved_appointment_accepts_valid_timezone_aware_interval() -> None:
    appointment = ReservedAppointment(
        appointment_id=APPOINTMENT_ID,
        start_at=START_AT,
        end_at=END_AT,
    )

    assert appointment.appointment_id == APPOINTMENT_ID
    assert appointment.start_at == START_AT
    assert appointment.end_at == END_AT


def test_reserved_appointment_rejects_naive_start_datetime() -> None:
    with pytest.raises(ValueError, match="start_at must be timezone-aware"):
        ReservedAppointment(
            appointment_id=APPOINTMENT_ID,
            start_at=datetime(2027, 1, 15, 9, 0),
            end_at=END_AT,
        )


def test_reserved_appointment_rejects_naive_end_datetime() -> None:
    with pytest.raises(ValueError, match="end_at must be timezone-aware"):
        ReservedAppointment(
            appointment_id=APPOINTMENT_ID,
            start_at=START_AT,
            end_at=datetime(2027, 1, 15, 9, 30),
        )


def test_reserved_appointment_rejects_invalid_interval() -> None:
    with pytest.raises(ValueError, match="end_at must be after start_at"):
        ReservedAppointment(
            appointment_id=APPOINTMENT_ID,
            start_at=END_AT,
            end_at=START_AT,
        )


def test_reserved_appointments_request_accepts_valid_values() -> None:
    request = ReservedAppointmentsRequest(
        doctor_id=DOCTOR_ID,
        effective_from=START_AT,
        page_size=50,
        cursor="next-page",
    )

    assert request.doctor_id == DOCTOR_ID
    assert request.effective_from == START_AT
    assert request.page_size == 50
    assert request.cursor == "next-page"


def test_reserved_appointments_request_rejects_naive_effective_date() -> None:
    with pytest.raises(ValueError, match="effective_from must be timezone-aware"):
        ReservedAppointmentsRequest(
            doctor_id=DOCTOR_ID,
            effective_from=datetime(2027, 1, 15, 9, 0),
        )


@pytest.mark.parametrize("page_size", [0, -1, 501])
def test_reserved_appointments_request_rejects_invalid_page_size(
    page_size: int,
) -> None:
    with pytest.raises(ValueError, match="page_size must be between 1 and 500"):
        ReservedAppointmentsRequest(
            doctor_id=DOCTOR_ID,
            effective_from=START_AT,
            page_size=page_size,
        )


def test_reserved_appointments_page_accepts_next_cursor() -> None:
    appointment = ReservedAppointment(
        appointment_id=APPOINTMENT_ID,
        start_at=START_AT,
        end_at=END_AT,
    )

    page = ReservedAppointmentsPage(
        appointments=(appointment,),
        next_cursor="next-page",
    )

    assert page.appointments == (appointment,)
    assert page.next_cursor == "next-page"


def test_availability_change_request_accepts_valid_values() -> None:
    request = AvailabilityChangeRequest(
        operation_id=OPERATION_ID,
        doctor_id=DOCTOR_ID,
        appointment_ids=(APPOINTMENT_ID,),
        cancellation_reason="Doctor availability changed",
    )

    assert request.operation_id == OPERATION_ID
    assert request.doctor_id == DOCTOR_ID
    assert request.appointment_ids == (APPOINTMENT_ID,)
    assert request.cancellation_reason == "Doctor availability changed"


def test_availability_change_request_rejects_empty_appointment_ids() -> None:
    with pytest.raises(
        ValueError,
        match="at least one appointment ID is required",
    ):
        AvailabilityChangeRequest(
            operation_id=OPERATION_ID,
            doctor_id=DOCTOR_ID,
            appointment_ids=(),
            cancellation_reason="Doctor availability changed",
        )


def test_availability_change_request_rejects_duplicate_appointment_ids() -> None:
    with pytest.raises(ValueError, match="appointment IDs must be unique"):
        AvailabilityChangeRequest(
            operation_id=OPERATION_ID,
            doctor_id=DOCTOR_ID,
            appointment_ids=(APPOINTMENT_ID, APPOINTMENT_ID),
            cancellation_reason="Doctor availability changed",
        )


def test_availability_change_request_rejects_empty_reason() -> None:
    with pytest.raises(
        ValueError,
        match="cancellation_reason cannot be empty",
    ):
        AvailabilityChangeRequest(
            operation_id=OPERATION_ID,
            doctor_id=DOCTOR_ID,
            appointment_ids=(APPOINTMENT_ID,),
            cancellation_reason=" ",
        )


def test_cancellation_outcome_accepts_cancelled_appointment() -> None:
    outcome = AppointmentCancellationOutcome(
        appointment_id=APPOINTMENT_ID,
        current_status="CANCELLED",
        cancelled=True,
    )

    assert outcome.cancelled is True
    assert outcome.current_status == "CANCELLED"


def test_cancellation_outcome_rejects_inconsistent_cancelled_status() -> None:
    with pytest.raises(
        ValueError,
        match="a cancelled appointment must have CANCELLED status",
    ):
        AppointmentCancellationOutcome(
            appointment_id=APPOINTMENT_ID,
            current_status="RESERVED",
            cancelled=True,
        )


def test_availability_change_result_accepts_successful_batch() -> None:
    outcome = AppointmentCancellationOutcome(
        appointment_id=APPOINTMENT_ID,
        current_status="CANCELLED",
        cancelled=True,
    )

    result = AvailabilityChangeResult(
        operation_id=OPERATION_ID,
        success=True,
        outcomes=(outcome,),
    )

    assert result.success is True
    assert result.operation_id == OPERATION_ID
    assert result.outcomes == (outcome,)


def test_successful_result_can_report_appointment_not_cancelled() -> None:
    outcome = AppointmentCancellationOutcome(
        appointment_id=APPOINTMENT_ID,
        current_status="COMPLETED",
        cancelled=False,
    )

    result = AvailabilityChangeResult(
        operation_id=OPERATION_ID,
        success=True,
        outcomes=(outcome,),
    )

    assert result.success is True
    assert result.outcomes[0].current_status == "COMPLETED"
    assert result.outcomes[0].cancelled is False


def test_availability_change_result_rejects_failure_without_reason() -> None:
    with pytest.raises(
        ValueError,
        match="a failed result must include a failure reason",
    ):
        AvailabilityChangeResult(
            operation_id=OPERATION_ID,
            success=False,
            outcomes=(),
        )


def test_failed_atomic_result_cannot_report_cancelled_appointments() -> None:
    outcome = AppointmentCancellationOutcome(
        appointment_id=APPOINTMENT_ID,
        current_status="CANCELLED",
        cancelled=True,
    )

    with pytest.raises(
        ValueError,
        match="a failed atomic operation cannot report cancellations",
    ):
        AvailabilityChangeResult(
            operation_id=OPERATION_ID,
            success=False,
            outcomes=(outcome,),
            failure_reason="Transaction failed",
        )


def test_availability_change_result_rejects_duplicate_outcomes() -> None:
    outcome = AppointmentCancellationOutcome(
        appointment_id=APPOINTMENT_ID,
        current_status="CANCELLED",
        cancelled=True,
    )

    with pytest.raises(
        ValueError,
        match="cancellation outcomes must have unique appointment IDs",
    ):
        AvailabilityChangeResult(
            operation_id=OPERATION_ID,
            success=True,
            outcomes=(outcome, outcome),
        )
