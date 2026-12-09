from app.application.dto.get_appointment_request import (
    GetAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)


class GetAppointmentUseCase:
    """Retrieve a single appointment by its ID."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: GetAppointmentRequest,
    ) -> Appointment:
        """Retrieve an appointment or raise an error if it does not exist."""

        appointment = self.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            raise AppointmentNotFoundError("Appointment not found.")

        return appointment