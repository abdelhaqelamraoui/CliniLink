from uuid import UUID

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import AccessDeniedError
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment


class GetPatientAppointmentsUseCase:
    """A patient's history (newest first): the patient themself, or staff."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, patient_id: UUID, viewer: Viewer) -> list[Appointment]:
        if viewer.user_id != patient_id and not viewer.is_staff:
            raise AccessDeniedError("You can only see your own appointments.")
        return self.unit_of_work.appointment_repository.find_by_patient_id(patient_id)
