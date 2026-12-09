from app.application import events
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy


class ExpireAppointmentsUseCase:
    """The periodic job.

    - CONFIRMED appointments whose patient has not checked in once 20% of the slot has
      passed become AUTO_CANCELLED_LATE (appointment.auto_cancelled_late);
    - CHECKED_IN visits never completed become EXPIRED some hours after their end
      (appointment.expired).

    One transaction per appointment, so one failure does not hold back the others."""

    def __init__(self, unit_of_work: UnitOfWork, policy: SchedulingPolicy) -> None:
        self.unit_of_work = unit_of_work
        self.policy = policy

    def execute(self) -> int:
        now = self.policy.now()
        repo = self.unit_of_work.appointment_repository
        changed = 0
        for candidate in repo.find_late_candidates(now):
            changed += self._apply(
                candidate.id,
                events.AUTO_CANCELLED_LATE,
                lambda a: a.cancel_if_late(now),
            )
        for candidate in repo.find_unfinished_candidates(
            now - self.policy.unfinished_grace
        ):
            changed += self._apply(
                candidate.id,
                events.EXPIRED,
                lambda a: a.expire_if_unfinished(now, self.policy.unfinished_grace),
            )
        return changed

    def _apply(self, appointment_id, routing_key, change) -> int:
        try:
            appointment = self.unit_of_work.appointment_repository.get_by_id(
                appointment_id, for_update=True
            )
            if appointment is None or not change(appointment):
                self.unit_of_work.rollback()
                return 0
            self.unit_of_work.appointment_repository.save(appointment)
            self.unit_of_work.record_event(
                routing_key,
                appointment,
                events.payload(appointment, self.policy.clinic_tz),
            )
            self.unit_of_work.commit()
            return 1
        except Exception:
            self.unit_of_work.rollback()
            raise
