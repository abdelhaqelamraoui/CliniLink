from abc import ABC, abstractmethod
from datetime import date, time
from uuid import UUID

from app.application.dto.availability_result import AvailabilityResult


class AvailabilityService(ABC):
    """doctor-availability-service (MS2): is this slot inside the doctor's schedule?

    Implemented by GET /internal/v1/doctors/{id}/slot-check with this service's
    Keycloak service account. Whether another patient already took the slot is
    checked here, by the database (one active appointment per doctor and start time).
    """

    @abstractmethod
    def check_availability(
        self, doctor_id: UUID, day: date, start: time
    ) -> AvailabilityResult:
        """Raises AvailabilityServiceUnavailableError when MS2 cannot answer."""
