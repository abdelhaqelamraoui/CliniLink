from uuid import uuid4

from app.application.dto.create_appointment_request import (
    CreateAppointmentRequest,
)
from app.application.interfaces.availability_service import AvailabilityService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus


class CreateAppointmentUseCase:
    """Handle the creation of a new appointment."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        availability_service: AvailabilityService,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.availability_service = availability_service

    def execute(
        self,
        request: CreateAppointmentRequest,
        commit: bool = True,
    ) -> Appointment:
        """Check availability, create the appointment, and save it."""

        try:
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

            self.unit_of_work.appointment_repository.save(appointment)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise