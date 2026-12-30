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

    def search_paginated(
        self,
        criteria: DoctorSearchCriteria,
        page: int,
        limit: int,
    ) -> tuple[list[Doctor], int]:
        """Retrieve one page of matching doctors and the total count."""
        if page < 1:
            raise ValueError("page must be at least 1")

        if limit < 1:
            raise ValueError("limit must be at least 1")

        doctors = self.search(criteria)
        total_records = len(doctors)
        start = (page - 1) * limit

        return doctors[start : start + limit], total_records

    @abstractmethod
    def save(self, doctor: Doctor) -> None:
        """Persist a doctor."""
        raise NotImplementedError

    @abstractmethod
    def get_by_user_id(self, user_id: UUID) -> Doctor | None:
        """Retrieve a doctor by the associated user ID."""
        ...
