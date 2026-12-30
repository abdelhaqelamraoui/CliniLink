from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.application.events import event_type
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.medical_report import MedicalReport
from app.infrastructure.persistence.completed_visit_repository_impl import (
    SqlAlchemyCompletedVisitRepository,
)
from app.infrastructure.persistence.report_repository_impl import SqlAlchemyReportRepository
from app.models import OutboxModel

PRODUCER = "medical-records-service"


class SqlAlchemyUnitOfWork(UnitOfWork):
    """SQLAlchemy implementation of the application Unit of Work."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.report_repository = SqlAlchemyReportRepository(session)
        self.completed_visit_repository = SqlAlchemyCompletedVisitRepository(session)

    def record_event(
        self,
        routing_key: str,
        report: MedicalReport,
        payload: dict,
        correlation_id: str | None = None,
    ) -> None:
        event_id = uuid4()
        self.session.add(
            OutboxModel(
                event_id=event_id,
                routing_key=routing_key,
                envelope={
                    "event_id": str(event_id),
                    "event_type": event_type(routing_key),
                    "event_version": 1,
                    "aggregate_id": str(report.id),
                    "aggregate_version": 1,  # a report never changes once written
                    "occurred_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                    "correlation_id": correlation_id or str(event_id),
                    "producer": PRODUCER,
                    "payload": payload,
                },
            )
        )

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
