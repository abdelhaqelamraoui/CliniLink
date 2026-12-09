from app.application.dto.verify_appointment_completion_request import (
    VerifyAppointmentCompletionRequest,
)
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)


class VerifyAppointmentCompletionUseCase:
    """Verify that an appointment is completed and belongs to a doctor."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(
        self,
        request: VerifyAppointmentCompletionRequest,
    ) -> bool:
        """Return whether the appointment is completed and doctor-owned."""

        appointment = self.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            return False

        return (
            appointment.status == AppointmentStatus.COMPLETED
            and appointment.doctor_id == request.doctor_id
        )