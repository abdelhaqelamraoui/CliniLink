from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.completed_visit import CompletedVisit


class CompletedVisitRepository(ABC):
    """Reads the completed visits recorded by the event consumer."""

    @abstractmethod
    def get(self, appointment_id: UUID) -> CompletedVisit | None:
        """One completed visit, or None when its event has not arrived."""

    @abstractmethod
    def find_without_report(self, doctor_id: UUID) -> list[CompletedVisit]:
        """A doctor's completed visits that have no report yet, latest first."""
