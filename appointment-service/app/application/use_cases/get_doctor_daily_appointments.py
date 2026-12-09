
from app.application.dto.get_doctor_daily_appointments_request import (
    GetDoctorDailyAppointmentsRequest,
)
from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import AppointmentRepository


class GetDoctorDailyAppointmentsUseCase:
    """Retrieve a doctor's appointments for a specific day."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: GetDoctorDailyAppointmentsRequest,
    ) -> list[Appointment]:
        """Retrieve and return the doctor's daily appointments."""

        return self.appointment_repository.find_by_doctor_and_date(
            doctor_id=request.doctor_id,
            appointment_date=request.appointment_date,
            timezone_name=request.timezone_name,
        )
