from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.application.dto.get_appointment_request import (
    GetAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.use_cases.get_appointment import (
    GetAppointmentUseCase,
)
from app.domain.entities.appointment import Appointment


class FakeAppointmentRepository:
    def __init__(self, appointment=None):
        self.appointment = appointment
        self.requested_appointment_id = None

    def get_by_id(self, appointment_id):
        self.requested_appointment_id = appointment_id
        return self.appointment


def create_appointment():
    start_at = datetime(
        2027, 3, 15, 10, 0, tzinfo=timezone.utc
    )

    return Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=None,
    )


def test_get_appointment_successfully():
    appointment = create_appointment()
    repository = FakeAppointmentRepository(
        appointment=appointment
    )
    use_case = GetAppointmentUseCase(repository)

    request = GetAppointmentRequest(
        appointment_id=appointment.id
    )

    result = use_case.execute(request)

    assert result == appointment
    assert repository.requested_appointment_id == appointment.id


def test_get_appointment_raises_error_when_not_found():
    appointment_id = uuid4()
    repository = FakeAppointmentRepository()
    use_case = GetAppointmentUseCase(repository)

    request = GetAppointmentRequest(
        appointment_id=appointment_id
    )

    with pytest.raises(AppointmentNotFoundError):
        use_case.execute(request)

    assert repository.requested_appointment_id == appointment_id