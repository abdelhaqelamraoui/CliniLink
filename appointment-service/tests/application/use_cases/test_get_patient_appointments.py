
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.application.dto.get_patient_appointments_request import (
    GetPatientAppointmentsRequest,
)
from app.application.use_cases.get_patient_appointments import (
    GetPatientAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment


class FakeAppointmentRepository:
    def __init__(self, appointments=None):
        self.appointments = appointments or []
        self.requested_patient_id = None

    def find_by_patient_id(self, patient_id):
        self.requested_patient_id = patient_id
        return self.appointments


def create_appointment(patient_id):
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    return Appointment(
        id=uuid4(),
        patient_id=patient_id,
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=None,
    )


def test_get_patient_appointments_successfully():
    patient_id = uuid4()

    first_appointment = create_appointment(patient_id)
    second_appointment = create_appointment(patient_id)

    repository = FakeAppointmentRepository(
        appointments=[first_appointment, second_appointment]
    )

    use_case = GetPatientAppointmentsUseCase(repository)

    request = GetPatientAppointmentsRequest(patient_id=patient_id)

    result = use_case.execute(request)

    assert result == [first_appointment, second_appointment]
    assert repository.requested_patient_id == patient_id


def test_get_patient_appointments_returns_empty_list():
    patient_id = uuid4()

    repository = FakeAppointmentRepository()
    use_case = GetPatientAppointmentsUseCase(repository)

    request = GetPatientAppointmentsRequest(patient_id=patient_id)

    result = use_case.execute(request)

    assert result == []
    assert repository.requested_patient_id == patient_id
