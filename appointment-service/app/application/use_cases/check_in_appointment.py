from app.application.dto.check_in_appointment_request import (
    CheckInAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment


class CheckInAppointmentUseCase:
    """Handle check-in for an existing appointment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
    ) -> None:
        self.unit_of_work = unit_of_work

    def execute(
        self,
        request: CheckInAppointmentRequest,
        commit: bool = True,
    ) -> Appointment:
        """Retrieve, check in, and save an appointment."""

        try:
            appointment = self.unit_of_work.appointment_repository.get_by_id(
                request.appointment_id
            )

            if appointment is None:
                raise AppointmentNotFoundError(
                    f"Appointment {request.appointment_id} was not found"
                )

            appointment.check_in(request.checked_in_at)

            self.unit_of_work.appointment_repository.save(appointment)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise