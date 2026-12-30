from uuid import UUID

from app.application.access import can_read, visible_to
from app.application.dto.viewer import Viewer
from app.application.exceptions.report_exceptions import NotFoundError
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.medical_report import MedicalReport


class GetReportUseCase:
    """One report, if this viewer may read it (404 otherwise, so ids are not probed)."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, report_id: UUID, viewer: Viewer) -> MedicalReport:
        report = self.unit_of_work.report_repository.get_by_id(report_id)
        if report is None or not can_read(viewer, report):
            raise NotFoundError("Report not found.")
        return visible_to(viewer, report)
