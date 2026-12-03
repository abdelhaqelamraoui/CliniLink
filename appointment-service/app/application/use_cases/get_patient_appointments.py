
from app.application.dto.get_patient_appointments_request import (
    GetPatientAppointmentsRequest,
)
from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import AppointmentRepository


class GetPatientAppointmentsUseCase:
    """Retrieve all appointments belonging to a patient."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: GetPatientAppointmentsRequest,
    ) -> list[Appointment]:
        """Retrieve and return the patient's appointment history."""

        return self.appointment_repository.find_by_patient_id(
            request.patient_id
        )
