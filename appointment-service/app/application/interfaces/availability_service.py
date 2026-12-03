from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from app.application.dto.availability_result import AvailabilityResult


class AvailabilityService(ABC):
    """Contract for checking doctor availability through MS2."""

    @abstractmethod
    def check_availability(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> AvailabilityResult:
        """Check availability and retrieve consultation price from MS2."""