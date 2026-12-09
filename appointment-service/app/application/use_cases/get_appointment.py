from uuid import UUID

from app.application.dto.viewer import Viewer
from app.application.interfaces.unit_of_work import UnitOfWork
from app.application.use_cases._common import load
from app.domain.entities.appointment import Appointment


class GetAppointmentUseCase:
    """One appointment, for its patient, its doctor or staff."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, appointment_id: UUID, viewer: Viewer) -> Appointment:
        return load(self.unit_of_work, appointment_id, viewer)


class FindBookingUseCase:
    """After a timeout: did the booking sent with this Idempotency-Key go through?"""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, idempotency_key: str, viewer: Viewer) -> Appointment | None:
        return self.unit_of_work.appointment_repository.get_by_idempotency_key(
            viewer.user_id, idempotency_key
        )
