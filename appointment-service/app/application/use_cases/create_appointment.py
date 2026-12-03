from uuid import uuid4

from app.application.dto.create_appointment_request import (
    CreateAppointmentRequest,
)
from app.application.interfaces.availability_service import AvailabilityService
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.repositories.appointment_repository import AppointmentRepository


class CreateAppointmentUseCase:
    """Handle the creation of a new appointment."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
        availability_service: AvailabilityService,
    ) -> None:
        self.appointment_repository = appointment_repository
        self.availability_service = availability_service

    def execute(
        self,
        request: CreateAppointmentRequest,
    ) -> Appointment:
        """Check availability, create the appointment, and save it."""

        availability = self.availability_service.check_availability(
            doctor_id=request.doctor_id,
            start_at=request.start_at,
            end_at=request.end_at,
        )

        appointment = Appointment(
            id=uuid4(),
            patient_id=request.patient_id,
            doctor_id=request.doctor_id,
            facility_id=request.facility_id,
            start_at=request.start_at,
            end_at=request.end_at,
            price=(
                availability.consultation_price
                if availability.is_available
                else None
            ),
        )

        if availability.is_available:
            appointment.transition_to(AppointmentStatus.RESERVED)
        else:
            appointment.transition_to(AppointmentStatus.REJECTED)

        self.appointment_repository.save(appointment)

        return appointment