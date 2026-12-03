from app.application.dto.cancel_appointment_request import (
    CancelAppointmentRequest,
)
from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import AppointmentRepository


class CancelAppointmentUseCase:
    """Handle the cancellation of an existing appointment."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: CancelAppointmentRequest,
    ) -> Appointment:
        """Retrieve, cancel, and save an appointment."""

        appointment = self.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            raise ValueError(
                f"Appointment {request.appointment_id} was not found"
            )

        appointment.cancel(
            reason=request.cancellation_reason,
            cancelled_by=request.cancelled_by,
        )

        self.appointment_repository.save(appointment)

        return appointment