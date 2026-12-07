from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.availability import Availability


class AvailabilityRepository(ABC):
    """Port for storing and retrieving doctor availability rules."""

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
