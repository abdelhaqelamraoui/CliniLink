from datetime import datetime, timezone
from uuid import uuid4

from app.application.dto.create_appointment_request import (
    CreateAppointmentRequest,
)
from app.application.dto.outbox_event import OutboxEvent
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
        correlation_id: str | None = None,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.availability_service = availability_service
        self.correlation_id = correlation_id or str(uuid4())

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

            if appointment.status == AppointmentStatus.RESERVED:
                event = OutboxEvent(
                    event_id=uuid4(),
                    event_type="AppointmentBooked",
                    event_version=1,
                    aggregate_id=appointment.id,
                    aggregate_version=appointment.version,
                    occurred_at=datetime.now(timezone.utc),
                    correlation_id=self.correlation_id,
                    producer="appointment-service",
                    payload={
                        "patient_id": str(appointment.patient_id),
                        "doctor_id": str(appointment.doctor_id),
                        "appointment_date": appointment.start_at.date().isoformat(),
                        "start_time": appointment.start_at.strftime("%H:%M"),
                        "end_time": appointment.end_at.strftime("%H:%M"),
                    },
                )

                self.unit_of_work.outbox_repository.add(event)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise