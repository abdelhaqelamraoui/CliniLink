from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.application.dto.verify_appointment_completion_request import (
    VerifyAppointmentCompletionRequest,
)
from app.application.use_cases.verify_appointment_completion import (
    VerifyAppointmentCompletionUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money


class FakeAppointmentRepository:
    def __init__(self, appointment=None):
        self.appointment = appointment
        self.requested_appointment_id = None

    def get_by_id(self, appointment_id):
        self.requested_appointment_id = appointment_id
        return self.appointment


def create_appointment(
    status=AppointmentStatus.RESERVED,
    doctor_id=None,
):
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    appointment = Appointment.reconstitute(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=doctor_id or uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("60.00"), "EUR"),
        status=status,
        version=1,
    )

    return appointment


from decimal import Decimal


def test_verifies_completed_appointment_owned_by_doctor():
    doctor_id = uuid4()
    appointment = create_appointment(doctor_id=doctor_id)
    appointment.complete()

    repository = FakeAppointmentRepository(appointment)
    use_case = VerifyAppointmentCompletionUseCase(repository)

    request = VerifyAppointmentCompletionRequest(
        appointment_id=appointment.id,
        doctor_id=doctor_id,
    )

    assert use_case.execute(request) is True
    assert repository.requested_appointment_id == appointment.id


def test_returns_false_when_appointment_does_not_exist():
    appointment_id = uuid4()
    repository = FakeAppointmentRepository()
    use_case = VerifyAppointmentCompletionUseCase(repository)

    request = VerifyAppointmentCompletionRequest(
        appointment_id=appointment_id,
        doctor_id=uuid4(),
    )

    assert use_case.execute(request) is False


def test_returns_false_when_appointment_is_not_completed():
    doctor_id = uuid4()
    appointment = create_appointment(doctor_id=doctor_id)

    repository = FakeAppointmentRepository(appointment)
    use_case = VerifyAppointmentCompletionUseCase(repository)

    request = VerifyAppointmentCompletionRequest(
        appointment_id=appointment.id,
        doctor_id=doctor_id,
    )

    assert use_case.execute(request) is False


def test_returns_false_when_appointment_belongs_to_another_doctor():
    appointment = create_appointment()
    appointment.complete()

    repository = FakeAppointmentRepository(appointment)
    use_case = VerifyAppointmentCompletionUseCase(repository)

    request = VerifyAppointmentCompletionRequest(
        appointment_id=appointment.id,
        doctor_id=uuid4(),
    )

    assert use_case.execute(request) is False