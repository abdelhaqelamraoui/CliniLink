from abc import ABC, abstractmethod
from uuid import UUID

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.dto.batch_cancel_appointments_result import (
    BatchCancelAppointmentsResult,
)

class AvailabilityChangeOperationRepository(ABC):
    """Contract for persisting availability-change operations."""

    @abstractmethod
    def operation_exists(self, operation_id: UUID) -> bool:
        """Check whether an operation ID has already been registered."""
        raise NotImplementedError

    @abstractmethod
    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> BatchCancelAppointmentsResult | None:
        """Return the completed result of an operation, if available."""
        raise NotImplementedError

    @abstractmethod
    def register_operation(
        self,
        request: BatchCancelAppointmentsRequest,
    ) -> None:
        """Register an operation before processing its appointments."""
        raise NotImplementedError

    @abstractmethod
    def matches_request(
        self,
        request: BatchCancelAppointmentsRequest,
    ) -> bool:
        """Check whether an operation ID belongs to the same request."""
        raise NotImplementedError

    @abstractmethod
    def save_result(
        self,
        result: BatchCancelAppointmentsResult,
    ) -> None:
        """Persist the completed result of an operation."""
        raise NotImplementedError