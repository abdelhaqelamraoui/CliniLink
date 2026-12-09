from uuid import UUID

from app.application import events
from app.application.dto.viewer import Viewer
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.application.use_cases._common import load, require_notice
from app.domain.entities.appointment import Appointment


class CancelAppointmentUseCase:
    """The patient (with enough notice), the doctor or staff cancels; publishes
    appointment.cancelled."""

    def __init__(self, unit_of_work: UnitOfWork, policy: SchedulingPolicy) -> None:
        self.unit_of_work = unit_of_work
        self.policy = policy

    def execute(
        self,
        appointment_id: UUID,
        viewer: Viewer,
        reason: str | None = None,
        correlation_id: str | None = None,
    ) -> Appointment:
        try:
            appointment = load(
                self.unit_of_work, appointment_id, viewer, for_update=True
            )
            require_notice(viewer, appointment, self.policy)
            appointment.cancel(reason, viewer.user_id)
            self.unit_of_work.appointment_repository.save(appointment)
            self.unit_of_work.record_event(
                events.CANCELLED,
                appointment,
                events.payload(
                    appointment,
                    self.policy.clinic_tz,
                    cancellation_reason=appointment.cancellation_reason,
                ),
                correlation_id,
            )
            self.unit_of_work.commit()
            return appointment
        except Exception:
            self.unit_of_work.rollback()
            raise
