from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.appointment import Appointment


class AppointmentRepository(ABC):
    """Contract for appointment persistence operations."""

    @abstractmethod
    def get_by_id(self, appointment_id: UUID) -> Appointment | None:
        """Retrieve an appointment by its ID."""

    @abstractmethod
    def save(self, appointment: Appointment) -> None:
        """Save a new appointment or update an existing one."""