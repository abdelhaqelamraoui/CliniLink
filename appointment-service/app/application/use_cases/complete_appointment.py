from app.application.dto.complete_appointment_request import (
    CompleteAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment


class CompleteAppointmentUseCase:
    """Handle the completion of an existing appointment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
    ) -> None:
        self.unit_of_work = unit_of_work

    def execute(
        self,
        request: CompleteAppointmentRequest,
        commit: bool = True,
    ) -> Appointment:
        """Retrieve, complete, and save an appointment."""

        try:
            appointment = self.unit_of_work.appointment_repository.get_by_id(
                request.appointment_id
            )

            if appointment is None:
                raise AppointmentNotFoundError(
                    f"Appointment {request.appointment_id} was not found"
                )

            appointment.complete()

            self.unit_of_work.appointment_repository.save(appointment)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise