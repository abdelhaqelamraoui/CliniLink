
from abc import ABC, abstractmethod
from uuid import UUID

from app.application.dto.outbox_event import OutboxEvent


class OutboxRepository(ABC):
    @abstractmethod
    def add(self, event: OutboxEvent) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_pending(self, limit: int = 50) -> list[OutboxEvent]:
        raise NotImplementedError

    @abstractmethod
    def get_attempts(self, event_id: UUID) -> int:
        raise NotImplementedError

    @abstractmethod
    def mark_published(self, event_id: UUID) -> None:
        raise NotImplementedError

    @abstractmethod
    def record_failure(
        self,
        event_id: UUID,
        error: str,
    ) -> int:
        raise NotImplementedError

    @abstractmethod
    def mark_dead_lettered(self, event_id: UUID) -> None:
        raise NotImplementedError
