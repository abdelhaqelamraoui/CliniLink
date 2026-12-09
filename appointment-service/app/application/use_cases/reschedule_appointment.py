from app.application.dto.reschedule_appointment_request import (
    RescheduleAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.exceptions.doctor_unavailable_error import (
    DoctorUnavailableError,
)
from app.application.interfaces.availability_service import AvailabilityService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment


class RescheduleAppointmentUseCase:
    """Handle the rescheduling of an existing appointment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        availability_service: AvailabilityService,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.availability_service = availability_service

    def execute(
        self,
        request: RescheduleAppointmentRequest,
        commit: bool = True,
    ) -> Appointment:
        """Check availability, reschedule, and save the appointment."""

        try:
            appointment = self.unit_of_work.appointment_repository.get_by_id(
                request.appointment_id
            )

            if appointment is None:
                raise AppointmentNotFoundError(
                    f"Appointment {request.appointment_id} was not found"
                )

            availability = self.availability_service.check_availability(
                doctor_id=appointment.doctor_id,
                start_at=request.new_start_at,
                end_at=request.new_end_at,
            )

            if not availability.is_available:
                raise DoctorUnavailableError(
                    "The doctor is not available at the requested time"
                )

            appointment.reschedule(
                new_start_at=request.new_start_at,
                new_end_at=request.new_end_at,
            )

            self.unit_of_work.appointment_repository.save(appointment)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise