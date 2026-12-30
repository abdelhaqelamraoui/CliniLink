from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.entities.availability import Availability
from app.domain.entities.schedule_version import ScheduleVersion


class AvailabilityRepository(ABC):
    """Port for storing availability rules and versioned doctor schedules."""

    @abstractmethod
    def get_by_id(
        self,
        doctor_id: UUID,
        availability_id: UUID,
    ) -> Availability | None:
        """Retrieve an availability rule belonging to a doctor."""
        raise NotImplementedError

    @abstractmethod
    def list_by_doctor(self, doctor_id: UUID) -> list[Availability]:
        """Retrieve all availability rules belonging to a doctor."""
        raise NotImplementedError

    @abstractmethod
    def save(self, doctor_id: UUID, availability: Availability) -> None:
        """Persist an availability rule for a doctor."""
        raise NotImplementedError

    @abstractmethod
    def get_schedule_for(
        self,
        doctor_id: UUID,
        at: datetime,
    ) -> ScheduleVersion | None:
        """Retrieve the latest schedule version effective at the given instant."""
        raise NotImplementedError

    @abstractmethod
    def list_versions(self, doctor_id: UUID) -> list[ScheduleVersion]:
        """Retrieve all schedule versions belonging to a doctor."""
        raise NotImplementedError

    @abstractmethod
    def activate_version(
        self,
        version: ScheduleVersion,
        *,
        commit: bool = True,
    ) -> None:
        """Atomically persist a complete schedule version."""
        raise NotImplementedError
