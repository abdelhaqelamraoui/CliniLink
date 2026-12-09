from uuid import uuid4

import pytest

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.dto.batch_cancel_appointments_result import (
    BatchCancelAppointmentsResult,
    UnchangedAppointment,
)
from app.domain.enums.appointment_status import AppointmentStatus


def test_batch_cancel_request_accepts_valid_data() -> None:
    operation_id = uuid4()
    doctor_id = uuid4()
    appointment_ids = (uuid4(), uuid4())

    request = BatchCancelAppointmentsRequest(
        operation_id=operation_id,
        doctor_id=doctor_id,
        appointment_ids=appointment_ids,
        cancellation_reason="Doctor availability changed",
    )

    assert request.operation_id == operation_id
    assert request.doctor_id == doctor_id
    assert request.appointment_ids == appointment_ids


def test_batch_cancel_request_converts_appointment_ids_to_tuple() -> None:
    appointment_ids = [uuid4(), uuid4()]

    request = BatchCancelAppointmentsRequest(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        appointment_ids=appointment_ids,
        cancellation_reason="Doctor availability changed",
    )

    assert request.appointment_ids == tuple(appointment_ids)


def test_batch_cancel_request_rejects_empty_appointment_ids() -> None:
    with pytest.raises(ValueError, match="At least one appointment ID"):
        BatchCancelAppointmentsRequest(
            operation_id=uuid4(),
            doctor_id=uuid4(),
            appointment_ids=(),
            cancellation_reason="Doctor availability changed",
        )


def test_batch_cancel_request_rejects_duplicate_appointment_ids() -> None:
    appointment_id = uuid4()

    with pytest.raises(ValueError, match="must be unique"):
        BatchCancelAppointmentsRequest(
            operation_id=uuid4(),
            doctor_id=uuid4(),
            appointment_ids=(appointment_id, appointment_id),
            cancellation_reason="Doctor availability changed",
        )


def test_batch_cancel_request_rejects_empty_reason() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        BatchCancelAppointmentsRequest(
            operation_id=uuid4(),
            doctor_id=uuid4(),
            appointment_ids=(uuid4(),),
            cancellation_reason="   ",
        )


def test_batch_cancel_request_rejects_non_uuid_operation_id() -> None:
    with pytest.raises(TypeError, match="Operation ID must be a UUID"):
        BatchCancelAppointmentsRequest(
            operation_id="not-a-uuid",
            doctor_id=uuid4(),
            appointment_ids=(uuid4(),),
            cancellation_reason="Doctor availability changed",
        )


def test_batch_cancel_result_accepts_valid_data() -> None:
    operation_id = uuid4()
    cancelled_id = uuid4()
    unchanged_id = uuid4()

    result = BatchCancelAppointmentsResult(
        operation_id=operation_id,
        cancelled_appointment_ids=(cancelled_id,),
        unchanged_appointments=(
            UnchangedAppointment(
                appointment_id=unchanged_id,
                current_status=AppointmentStatus.RESERVED,
            ),
        ),
    )

    assert result.operation_id == operation_id
    assert result.cancelled_appointment_ids == (cancelled_id,)
    assert len(result.unchanged_appointments) == 1


def test_batch_cancel_result_rejects_duplicate_cancelled_ids() -> None:
    appointment_id = uuid4()

    with pytest.raises(ValueError, match="must be unique"):
        BatchCancelAppointmentsResult(
            operation_id=uuid4(),
            cancelled_appointment_ids=(appointment_id, appointment_id),
            unchanged_appointments=(),
        )


def test_batch_cancel_result_rejects_duplicate_unchanged_ids() -> None:
    appointment_id = uuid4()
    unchanged = UnchangedAppointment(
        appointment_id=appointment_id,
        current_status=AppointmentStatus.RESERVED,
    )

    with pytest.raises(ValueError, match="must be unique"):
        BatchCancelAppointmentsResult(
            operation_id=uuid4(),
            cancelled_appointment_ids=(),
            unchanged_appointments=(unchanged, unchanged),
        )


def test_batch_cancel_result_rejects_id_in_both_groups() -> None:
    appointment_id = uuid4()

    with pytest.raises(ValueError, match="both cancelled and unchanged"):
        BatchCancelAppointmentsResult(
            operation_id=uuid4(),
            cancelled_appointment_ids=(appointment_id,),
            unchanged_appointments=(
                UnchangedAppointment(
                    appointment_id=appointment_id,
                    current_status=AppointmentStatus.RESERVED,
                ),
            ),
        )