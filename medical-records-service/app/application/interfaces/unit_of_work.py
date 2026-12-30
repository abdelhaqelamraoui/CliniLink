from abc import ABC, abstractmethod

from app.domain.entities.medical_report import MedicalReport
from app.domain.repositories.completed_visit_repository import CompletedVisitRepository
from app.domain.repositories.report_repository import ReportRepository


class UnitOfWork(ABC):
    """One database transaction: a report and the event it publishes (outbox) commit or roll
    back together."""

    report_repository: ReportRepository
    completed_visit_repository: CompletedVisitRepository

    @abstractmethod
    def record_event(
        self,
        routing_key: str,
        report: MedicalReport,
        payload: dict,
        correlation_id: str | None = None,
    ) -> None:
        """Add a report.* event to the outbox; the relay publishes it after commit."""

    @abstractmethod
    def commit(self) -> None:
        """Commit the current transaction."""

    @abstractmethod
    def rollback(self) -> None:
        """Roll back the current transaction."""
