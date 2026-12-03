from app.application.dto.complete_appointment_request import (
    CompleteAppointmentRequest,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.repositories.appointment_repository import AppointmentRepository


class CompleteAppointmentUseCase:
    """Handle the completion of an existing appointment."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: CompleteAppointmentRequest,
    ) -> Appointment:
        """Retrieve, complete, and save an appointment."""

        appointment = self.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            raise ValueError(
                f"Appointment {request.appointment_id} was not found"
            )

        appointment.transition_to(AppointmentStatus.COMPLETED)

        self.appointment_repository.save(appointment)

        return appointment