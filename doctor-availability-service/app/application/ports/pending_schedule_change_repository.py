from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.pending_schedule_change import PendingScheduleChange

from app.domain.entities.schedule_version import ScheduleVersion


class PendingScheduleChangeRepository(ABC):
    """Port for persisting and recovering schedule changes."""

    @abstractmethod
    def get_by_operation_id(
        self,
        operation_id: UUID,
    ) -> PendingScheduleChange | None:
        """Retrieve a schedule change by its operation identifier."""
        raise NotImplementedError

    @abstractmethod
    def get_pending_by_doctor(
        self,
        doctor_id: UUID,
    ) -> PendingScheduleChange | None:
        """Retrieve a non-activated schedule change for a doctor."""
        raise NotImplementedError

    @abstractmethod
    def save(
        self,
        change: PendingScheduleChange,
        *,
        commit: bool = True,
    ) -> None:
        """Persist a new pending change and establish its booking block."""
        raise NotImplementedError

    @abstractmethod
    def update(
        self,
        change: PendingScheduleChange,
        *,
        commit: bool = True,
    ) -> None:
        """Persist a schedule change state transition."""
        raise NotImplementedError

    @abstractmethod
    def activate(
        self,
        change: PendingScheduleChange,
        version: ScheduleVersion,
    ) -> None:
        """Atomically activate a resolved schedule change."""
        raise NotImplementedError