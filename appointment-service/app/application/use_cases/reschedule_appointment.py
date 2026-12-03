from app.application.dto.reschedule_appointment_request import (
    RescheduleAppointmentRequest,
)
from app.application.interfaces.availability_service import AvailabilityService
from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import AppointmentRepository


class RescheduleAppointmentUseCase:
    """Handle the rescheduling of an existing appointment."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
        availability_service: AvailabilityService,
    ) -> None:
        self.appointment_repository = appointment_repository
        self.availability_service = availability_service

    def execute(
        self,
        request: RescheduleAppointmentRequest,
    ) -> Appointment:
        """Check availability, reschedule, and save the appointment."""

        appointment = self.appointment_repository.get_by_id(
            request.appointment_id
        )

        if appointment is None:
            raise ValueError(
                f"Appointment {request.appointment_id} was not found"
            )

        availability = self.availability_service.check_availability(
            doctor_id=appointment.doctor_id,
            start_at=request.new_start_at,
            end_at=request.new_end_at,
        )

        if not availability.is_available:
            raise ValueError(
                "The doctor is not available at the requested time"
            )

        appointment.reschedule(
            new_start_at=request.new_start_at,
            new_end_at=request.new_end_at,
        )

        self.appointment_repository.save(appointment)

        return appointment