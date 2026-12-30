from uuid import UUID

from app.application.access import require_doctor_reports, require_patient_reports, visible_to
from app.application.dto.viewer import Viewer
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.medical_report import MedicalReport


class ListPatientReportsUseCase:
    """A patient's report history (FR17), latest visit first."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, patient_id: UUID, viewer: Viewer) -> list[MedicalReport]:
        require_patient_reports(viewer, patient_id)
        reports = self.unit_of_work.report_repository.find_by_patient_id(patient_id)
        return [visible_to(viewer, r) for r in reports]


class ListDoctorReportsUseCase:
    """The reports a doctor wrote, latest visit first."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, doctor_id: UUID, viewer: Viewer) -> list[MedicalReport]:
        require_doctor_reports(viewer, doctor_id)
        reports = self.unit_of_work.report_repository.find_by_doctor_id(doctor_id)
        return [visible_to(viewer, r) for r in reports]
