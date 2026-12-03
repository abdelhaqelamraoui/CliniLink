from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dto.complete_appointment_request import (
    CompleteAppointmentRequest,
)
from app.application.use_cases.complete_appointment import (
    CompleteAppointmentUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    InvalidAppointmentTransitionError,
)
from app.domain.value_objects.money import Money


class FakeAppointmentRepository:
    def __init__(self):
        self.appointments = {}
        self.saved_appointment = None

    def get_by_id(self, appointment_id):
        return self.appointments.get(appointment_id)

    def save(self, appointment):
        self.appointments[appointment.id] = appointment
        self.saved_appointment = appointment


@pytest.fixture
def reserved_appointment():
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("50.00"), "EUR"),
    )

    appointment.transition_to(AppointmentStatus.RESERVED)

    return appointment


def test_complete_appointment_successfully(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment

    use_case = CompleteAppointmentUseCase(repository)

    request = CompleteAppointmentRequest(
        appointment_id=reserved_appointment.id,
    )

    result = use_case.execute(request)

    assert result.status == AppointmentStatus.COMPLETED
    assert result.version == 1
    assert repository.saved_appointment is result


def test_complete_appointment_not_found():
    repository = FakeAppointmentRepository()
    use_case = CompleteAppointmentUseCase(repository)

    request = CompleteAppointmentRequest(
        appointment_id=uuid4(),
    )

    with pytest.raises(ValueError, match="was not found"):
        use_case.execute(request)

    assert repository.saved_appointment is None


def test_complete_non_reserved_appointment_is_rejected(
    reserved_appointment,
):
    reserved_appointment.transition_to(AppointmentStatus.CANCELLED)

    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment

    use_case = CompleteAppointmentUseCase(repository)

    request = CompleteAppointmentRequest(
        appointment_id=reserved_appointment.id,
    )

    with pytest.raises(InvalidAppointmentTransitionError):
        use_case.execute(request)

    assert reserved_appointment.status == AppointmentStatus.CANCELLED
    assert repository.saved_appointment is None