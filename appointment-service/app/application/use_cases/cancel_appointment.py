from app.application.dto.cancel_appointment_request import (
    CancelAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment


class CancelAppointmentUseCase:
    """Handle the cancellation of an existing appointment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
    ) -> None:
        self.unit_of_work = unit_of_work

    def execute(
        self,
        request: CancelAppointmentRequest,
        commit: bool = True,
    ) -> Appointment:
        """Retrieve, cancel, and save an appointment."""

        appointment = self.unit_of_work.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            raise AppointmentNotFoundError(
                f"Appointment {request.appointment_id} was not found"
            )

        try:
            appointment.cancel(
                reason=request.cancellation_reason,
                cancelled_by=request.cancelled_by,
            )

            self.unit_of_work.appointment_repository.save(appointment)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise