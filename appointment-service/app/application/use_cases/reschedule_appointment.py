from datetime import datetime, timezone
from uuid import uuid4

from app.application.dto.outbox_event import OutboxEvent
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
        correlation_id: str | None = None,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.availability_service = availability_service
        self.correlation_id = correlation_id or str(uuid4())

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

            previous_start_at = appointment.start_at
            previous_end_at = appointment.end_at

            appointment.reschedule(
                new_start_at=request.new_start_at,
                new_end_at=request.new_end_at,
            )

            self.unit_of_work.appointment_repository.save(appointment)

            event = OutboxEvent(
                event_id=uuid4(),
                event_type="AppointmentRescheduled",
                event_version=1,
                aggregate_id=appointment.id,
                aggregate_version=appointment.version,
                occurred_at=datetime.now(timezone.utc),
                correlation_id=self.correlation_id,
                producer="appointment-service",
                payload={
                    "patient_id": str(appointment.patient_id),
                    "doctor_id": str(appointment.doctor_id),
                    "previous_appointment_date": (
                        previous_start_at.date().isoformat()
                    ),
                    "previous_start_time": previous_start_at.strftime("%H:%M"),
                    "previous_end_time": previous_end_at.strftime("%H:%M"),
                    "new_appointment_date": (
                        appointment.start_at.date().isoformat()
                    ),
                    "new_start_time": appointment.start_at.strftime("%H:%M"),
                    "new_end_time": appointment.end_at.strftime("%H:%M"),
                },
            )

            self.unit_of_work.outbox_repository.add(event)

            if commit:
                self.unit_of_work.commit()

            return appointment

        except Exception:
            self.unit_of_work.rollback()
            raise