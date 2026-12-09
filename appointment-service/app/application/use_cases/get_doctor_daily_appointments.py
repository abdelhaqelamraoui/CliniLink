from datetime import date, datetime, time, timedelta
from uuid import UUID

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import AccessDeniedError
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.policy import SchedulingPolicy
from app.domain.entities.appointment import Appointment


class GetDoctorDailyAppointmentsUseCase:
    """A doctor's appointments on one clinic-local day: the doctor themself, or
    staff.
    """

    def __init__(self, unit_of_work: UnitOfWork, policy: SchedulingPolicy) -> None:
        self.unit_of_work = unit_of_work
        self.policy = policy

    def execute(self, doctor_id: UUID, day: date, viewer: Viewer) -> list[Appointment]:
        if viewer.user_id != doctor_id and not viewer.is_staff:
            raise AccessDeniedError("You can only see your own agenda.")
        start = datetime.combine(day, time(0), tzinfo=self.policy.clinic_tz)
        end = datetime.combine(
            day + timedelta(days=1), time(0), tzinfo=self.policy.clinic_tz
        )
        return self.unit_of_work.appointment_repository.find_by_doctor_between(
            doctor_id, start, end
        )
