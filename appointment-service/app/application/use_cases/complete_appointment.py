"""Changes made by the care team: check-in, no-show, completion."""

from uuid import UUID

from app.application import events
from app.application.dto.viewer import Viewer
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.application.use_cases._common import load, require_care_team
from app.domain.entities.appointment import Appointment


class _CareTeamUseCase:
    routing_key: str

    def __init__(self, unit_of_work: UnitOfWork, policy: SchedulingPolicy) -> None:
        self.unit_of_work = unit_of_work
        self.policy = policy

    def change(self, appointment: Appointment) -> None:
        raise NotImplementedError

    def execute(
        self, appointment_id: UUID, viewer: Viewer, correlation_id: str | None = None
    ) -> Appointment:
        try:
            appointment = load(
                self.unit_of_work, appointment_id, viewer, for_update=True
            )
            require_care_team(viewer, appointment)
            self.change(appointment)
            self.unit_of_work.appointment_repository.save(appointment)
            self.unit_of_work.record_event(
                self.routing_key,
                appointment,
                events.payload(appointment, self.policy.clinic_tz),
                correlation_id,
            )
            self.unit_of_work.commit()
            return appointment
        except Exception:
            self.unit_of_work.rollback()
            raise


class CheckInAppointmentUseCase(_CareTeamUseCase):
    """The patient has arrived: queue-resource-service marks the queue entry."""

    routing_key = events.CHECKED_IN

    def change(self, appointment: Appointment) -> None:
        appointment.check_in(self.policy.now())


class MarkNoShowUseCase(_CareTeamUseCase):
    routing_key = events.NO_SHOW

    def change(self, appointment: Appointment) -> None:
        appointment.mark_no_show(self.policy.now())


class CompleteAppointmentUseCase(_CareTeamUseCase):
    """The consultation took place: the patient can rate it and the doctor write a
    report.
    """

    routing_key = events.COMPLETED

    def change(self, appointment: Appointment) -> None:
        appointment.complete()
