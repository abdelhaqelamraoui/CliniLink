from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from uuid import UUID

from app.application import events
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy


@dataclass(frozen=True, slots=True)
class DoctorAbsence:
    event_id: UUID
    correlation_id: str | None
    absence_id: UUID
    doctor_id: UUID
    from_date: date
    to_date: date  # inclusive


class CancelForDoctorAbsenceUseCase:
    """Consumer of doctor.absence_recorded: every active appointment of the doctor in
    the absence becomes CANCELLED_DOCTOR_ABSENT and gets its own
    appointment.cancelled_doctor_absent event (same correlation id). A redelivered
    event changes nothing.
    """

    def __init__(self, unit_of_work: UnitOfWork, policy: SchedulingPolicy) -> None:
        self.unit_of_work = unit_of_work
        self.policy = policy

    def execute(self, absence: DoctorAbsence) -> int:
        tz = self.policy.clinic_tz
        repo = self.unit_of_work.appointment_repository
        try:
            if not self.unit_of_work.first_delivery(absence.event_id):
                self.unit_of_work.rollback()
                return 0
            start = datetime.combine(absence.from_date, time(0), tzinfo=tz)
            end = datetime.combine(
                absence.to_date + timedelta(days=1), time(0), tzinfo=tz
            )
            cancelled = 0
            for found in repo.find_active_for_doctor_between(
                absence.doctor_id, start, end
            ):
                appointment = repo.get_by_id(found.id, for_update=True)
                if appointment is None or not appointment.cancel_for_absence(
                    absence.absence_id
                ):
                    continue
                repo.save(appointment)
                self.unit_of_work.record_event(
                    events.CANCELLED_DOCTOR_ABSENT,
                    appointment,
                    events.payload(appointment, tz, absence_id=str(absence.absence_id)),
                    absence.correlation_id,
                )
                cancelled += 1
            self.unit_of_work.commit()
            return cancelled
        except Exception:
            self.unit_of_work.rollback()
            raise
