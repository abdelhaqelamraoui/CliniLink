from abc import ABC, abstractmethod

from app.application.interfaces.availability_change_operation_repository import (
    AvailabilityChangeOperationRepository,
)
from app.domain.repositories.appointment_repository import AppointmentRepository


class UnitOfWork(ABC):
    """Contract for managing application-level database transactions."""

    appointment_repository: AppointmentRepository
    availability_change_operation_repository: (
        AvailabilityChangeOperationRepository
    )

    @abstractmethod
    def commit(self) -> None:
        """Commit the current transaction."""
        raise NotImplementedError

    @abstractmethod
    def rollback(self) -> None:
        """Roll back the current transaction."""
        raise NotImplementedError