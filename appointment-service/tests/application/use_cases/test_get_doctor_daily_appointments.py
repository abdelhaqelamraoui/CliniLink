
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from app.application.dto.get_doctor_daily_appointments_request import (
    GetDoctorDailyAppointmentsRequest,
)
from app.application.use_cases.get_doctor_daily_appointments import (
    GetDoctorDailyAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment


class FakeAppointmentRepository:
    def __init__(self, appointments=None):
        self.appointments = appointments or []
        self.requested_doctor_id = None
        self.requested_date = None
        self.requested_timezone = None

    def find_by_doctor_and_date(
        self,
        doctor_id,
        appointment_date,
        timezone_name,
    ):
        self.requested_doctor_id = doctor_id
        self.requested_date = appointment_date
        self.requested_timezone = timezone_name
        return self.appointments


def create_appointment(doctor_id):
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    return Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=doctor_id,
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=None,
    )


def test_get_doctor_daily_appointments_successfully():
    doctor_id = uuid4()
    appointment_date = date(2027, 3, 15)

    first_appointment = create_appointment(doctor_id)
    second_appointment = create_appointment(doctor_id)

    repository = FakeAppointmentRepository(
        appointments=[first_appointment, second_appointment]
    )

    use_case = GetDoctorDailyAppointmentsUseCase(repository)

    request = GetDoctorDailyAppointmentsRequest(
        doctor_id=doctor_id,
        appointment_date=appointment_date,
        timezone_name="Europe/Paris",
    )

    result = use_case.execute(request)

    assert result == [first_appointment, second_appointment]
    assert repository.requested_doctor_id == doctor_id
    assert repository.requested_date == appointment_date
    assert repository.requested_timezone == "Europe/Paris"


def test_get_doctor_daily_appointments_returns_empty_list():
    doctor_id = uuid4()
    appointment_date = date(2027, 3, 15)

    repository = FakeAppointmentRepository()
    use_case = GetDoctorDailyAppointmentsUseCase(repository)

    request = GetDoctorDailyAppointmentsRequest(
        doctor_id=doctor_id,
        appointment_date=appointment_date,
        timezone_name="Europe/Paris",
    )

    result = use_case.execute(request)

    assert result == []
    assert repository.requested_doctor_id == doctor_id
    assert repository.requested_date == appointment_date
    assert repository.requested_timezone == "Europe/Paris"
