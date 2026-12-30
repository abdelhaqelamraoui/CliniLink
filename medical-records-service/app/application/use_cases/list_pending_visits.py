from app.application.access import require_doctor
from app.application.dto.viewer import Viewer
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.completed_visit import CompletedVisit


class ListPendingVisitsUseCase:
    """The signed-in doctor's completed visits that have no report yet."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, viewer: Viewer) -> list[CompletedVisit]:
        require_doctor(viewer)
        return self.unit_of_work.completed_visit_repository.find_without_report(viewer.user_id)
