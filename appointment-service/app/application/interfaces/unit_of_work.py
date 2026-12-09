
from abc import ABC, abstractmethod

from app.domain.repositories.appointment_repository import AppointmentRepository


class UnitOfWork(ABC):
    """Contract for managing application-level database transactions."""

    appointment_repository: AppointmentRepository

    @abstractmethod
    def commit(self) -> None:
        """Commit the current transaction."""

    @abstractmethod
    def rollback(self) -> None:
        """Roll back the current transaction."""
