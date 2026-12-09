from datetime import UTC, datetime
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
from app.application.ports.appointment_client import AppointmentClient


class FakeAppointmentClient(AppointmentClient):
    """Test implementation of the MS3 appointment client port."""

    def __init__(self) -> None:
        self.reserved_request = None
        self.cancellation_request = None
        self.reserved_page = ReservedAppointmentsPage(appointments=())
        self.cancellation_result = None

    def get_reserved_appointments(
        self,
        request: ReservedAppointmentsRequest,
    ) -> ReservedAppointmentsPage:
        self.reserved_request = request
        return self.reserved_page

    def cancel_appointments(
        self,
        request: AvailabilityChangeRequest,
    ) -> AvailabilityChangeResult:
        self.cancellation_request = request
        if self.cancellation_result is None:
            raise RuntimeError("No cancellation result configured")
        return self.cancellation_result


def test_appointment_client_is_abstract() -> None:
    with pytest.raises(TypeError):
        AppointmentClient()


def test_fake_client_retrieves_reserved_appointments() -> None:
    doctor_id = uuid4()
    appointment_id = uuid4()
    effective_from = datetime(2027, 1, 15, 9, 0, tzinfo=UTC)

    appointment = ReservedAppointment(
        appointment_id=appointment_id,
        start_at=effective_from,
        end_at=datetime(2027, 1, 15, 9, 30, tzinfo=UTC),
    )
    expected_page = ReservedAppointmentsPage(
        appointments=(appointment,),
        next_cursor="next-page",
    )

    client = FakeAppointmentClient()
    client.reserved_page = expected_page

    request = ReservedAppointmentsRequest(
        doctor_id=doctor_id,
        effective_from=effective_from,
    )

    result = client.get_reserved_appointments(request)

    assert client.reserved_request == request
    assert result == expected_page
    assert result.appointments[0].appointment_id == appointment_id
    assert result.next_cursor == "next-page"


def test_fake_client_cancels_requested_appointments() -> None:
    operation_id = uuid4()
    doctor_id = uuid4()
    appointment_id = uuid4()

    request = AvailabilityChangeRequest(
        operation_id=operation_id,
        doctor_id=doctor_id,
        appointment_ids=(appointment_id,),
        cancellation_reason="Doctor availability changed",
    )

    outcome = AppointmentCancellationOutcome(
        appointment_id=appointment_id,
        current_status="CANCELLED",
        cancelled=True,
    )
    expected_result = AvailabilityChangeResult(
        operation_id=operation_id,
        success=True,
        outcomes=(outcome,),
    )

    client = FakeAppointmentClient()
    client.cancellation_result = expected_result

    result = client.cancel_appointments(request)

    assert client.cancellation_request == request
    assert result == expected_result
    assert result.operation_id == operation_id


def test_fake_client_reports_cancellation_failure() -> None:
    request = AvailabilityChangeRequest(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        appointment_ids=(uuid4(),),
        cancellation_reason="Doctor availability changed",
    )

    client = FakeAppointmentClient()

    with pytest.raises(
        RuntimeError,
        match="No cancellation result configured",
    ):
        client.cancel_appointments(request)
