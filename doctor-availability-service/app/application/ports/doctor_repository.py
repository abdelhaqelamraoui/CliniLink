from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.doctor import Doctor
from app.domain.value_objects.doctor_search_criteria import DoctorSearchCriteria


class DoctorRepository(ABC):
    """Port for storing and retrieving doctors."""

    @abstractmethod
    def get_by_id(self, doctor_id: UUID) -> Doctor | None:
        """Retrieve a doctor by its identifier."""
        raise NotImplementedError

    @abstractmethod
    def search(self, criteria: DoctorSearchCriteria) -> list[Doctor]:
        """Retrieve doctors matching the supplied search criteria."""
        raise NotImplementedError

    @abstractmethod
    def save(self, doctor: Doctor) -> None:
        """Persist a doctor."""
        raise NotImplementedError
