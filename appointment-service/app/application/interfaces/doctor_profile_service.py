from abc import ABC, abstractmethod
from uuid import UUID


class DoctorProfileService(ABC):
    """Application-facing contract for retrieving doctor profile data."""

    @abstractmethod
    def get_timezone(self, doctor_id: UUID) -> str:
        """Return the doctor's IANA timezone name."""
        raise NotImplementedError