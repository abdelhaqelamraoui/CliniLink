from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import AccessDeniedError
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.domain.enums.appointment_status import AppointmentStatus

CANCELLED = frozenset(
    {
        AppointmentStatus.CANCELLED,
        AppointmentStatus.AUTO_CANCELLED_LATE,
        AppointmentStatus.CANCELLED_DOCTOR_ABSENT,
    }
)


@dataclass(frozen=True, slots=True)
class DailyStats:
    day: date
    by_status: dict[str, int]

    @property
    def cancelled(self) -> int:
        return sum(self.by_status.get(s.value, 0) for s in CANCELLED)

    @property
    def booked(self) -> int:
        """Appointments of the day that were not cancelled."""
        return sum(self.by_status.values()) - self.cancelled


class GetDailyStatsUseCase:
    """Appointment counts of one clinic-local day, for the back-office (staff)."""

    def __init__(self, unit_of_work: UnitOfWork, policy: SchedulingPolicy) -> None:
        self.unit_of_work = unit_of_work
        self.policy = policy

    def execute(self, day: date, viewer: Viewer) -> DailyStats:
        if not viewer.is_staff:
            raise AccessDeniedError("Only staff can see the clinic's figures.")
        start = datetime.combine(day, time(0), tzinfo=self.policy.clinic_tz)
        end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=self.policy.clinic_tz)
        counts = self.unit_of_work.appointment_repository.count_by_status_between(start, end)
        return DailyStats(day, {s.value: counts.get(s.value, 0) for s in AppointmentStatus})
