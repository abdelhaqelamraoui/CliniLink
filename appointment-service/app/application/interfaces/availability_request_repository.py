from abc import ABC, abstractmethod
from uuid import UUID

from app.application.dto.availability_change_request import (
    AvailabilityChangeRequest,
)
from app.application.dto.availability_change_result import (
    AvailabilityChangeResult,
)


class AvailabilityRequestRepository(ABC):
    """Persistence contract for affected-period availability requests."""

    @abstractmethod
    def operation_exists(self, operation_id: UUID) -> bool:
        raise NotImplementedError

    @abstractmethod
    def get_result(
        self,
        operation_id: UUID,
    ) -> AvailabilityChangeResult | None:
        raise NotImplementedError

    @abstractmethod
    def register(
        self,
        request: AvailabilityChangeRequest,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def matches(
        self,
        request: AvailabilityChangeRequest,
    ) -> bool:
        raise NotImplementedError

    @abstractmethod
    def save_result(
        self,
        result: AvailabilityChangeResult,
    ) -> None:
        raise NotImplementedError