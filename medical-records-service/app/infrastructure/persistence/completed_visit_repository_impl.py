from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.completed_visit import CompletedVisit
from app.domain.repositories.completed_visit_repository import CompletedVisitRepository
from app.models import CompletedVisitModel, ReportModel


class SqlAlchemyCompletedVisitRepository(CompletedVisitRepository):
    """SQLAlchemy implementation of the completed visit repository."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, appointment_id: UUID) -> CompletedVisit | None:
        row = self.session.get(CompletedVisitModel, appointment_id)
        return self._to_entity(row) if row else None

    def find_without_report(self, doctor_id: UUID) -> list[CompletedVisit]:
        written = select(ReportModel.appointment_id)
        rows = self.session.scalars(
            select(CompletedVisitModel)
            .where(
                CompletedVisitModel.doctor_id == doctor_id,
                CompletedVisitModel.appointment_id.not_in(written),
            )
            .order_by(CompletedVisitModel.visit_date.desc())
        )
        return [self._to_entity(row) for row in rows]

    @staticmethod
    def _to_entity(row: CompletedVisitModel) -> CompletedVisit:
        return CompletedVisit(row.appointment_id, row.patient_id, row.doctor_id, row.visit_date)
