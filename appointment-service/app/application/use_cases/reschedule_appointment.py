from datetime import datetime
from uuid import UUID

from app.application import events
from app.application.dto.viewer import Viewer
from app.application.exceptions.doctor_unavailable_error import DoctorUnavailableError
from app.application.interfaces.availability_service import AvailabilityService
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.application.use_cases._common import load, require_notice
from app.domain.entities.appointment import Appointment


class RescheduleAppointmentUseCase:
    """Move a CONFIRMED appointment to another slot of the same doctor; publishes
    appointment.rescheduled with the previous time."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
        availability_service: AvailabilityService,
        policy: SchedulingPolicy,
    ) -> None:
        self.unit_of_work = unit_of_work
        self.availability_service = availability_service
        self.policy = policy

    def execute(
        self,
        appointment_id: UUID,
        new_start_at: datetime,
        viewer: Viewer,
        correlation_id: str | None = None,
    ) -> Appointment:
        tz = self.policy.clinic_tz
        try:
            appointment = load(
                self.unit_of_work, appointment_id, viewer, for_update=True
            )
            require_notice(viewer, appointment, self.policy)
            local = new_start_at.astimezone(tz).replace(second=0, microsecond=0)
            result = self.availability_service.check_availability(
                appointment.doctor_id, local.date(), local.time()
            )
            if not result.is_available:
                raise DoctorUnavailableError(
                    "This slot cannot be booked.", reason=result.reason or "UNAVAILABLE"
                )
            previous = events.local_parts(appointment.start_at, appointment.end_at, tz)
            appointment.reschedule(
                local, datetime.combine(local.date(), result.end_time, tz)
            )
            self.unit_of_work.appointment_repository.save(appointment)
            self.unit_of_work.record_event(
                events.RESCHEDULED,
                appointment,
                events.payload(
                    appointment,
                    tz,
                    previous_appointment_date=previous["appointment_date"],
                    previous_start_time=previous["start_time"],
                    previous_end_time=previous["end_time"],
                ),
                correlation_id,
            )
            self.unit_of_work.commit()
            return appointment
        except Exception:
            self.unit_of_work.rollback()
            raise
