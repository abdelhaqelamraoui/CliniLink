from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID


class IdempotencyRepository(ABC):
    """Contract for storing and retrieving idempotent API operations."""

    @abstractmethod
    def get(
        self,
        operation: str,
        idempotency_key: UUID,
    ) -> dict[str, Any] | None:
        """Retrieve an idempotency record."""
        raise NotImplementedError

    @abstractmethod
    def register(
        self,
        operation: str,
        idempotency_key: UUID,
        request_hash: str,
    ) -> None:
        """Register a pending operation."""
        raise NotImplementedError

    @abstractmethod
    def save_response(
        self,
        operation: str,
        idempotency_key: UUID,
        response_body: dict[str, Any],
        response_status: int,
    ) -> None:
        """Store the original response for an operation."""
        raise NotImplementedError