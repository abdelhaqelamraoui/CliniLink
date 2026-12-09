from abc import ABC, abstractmethod
from datetime import date, datetime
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

    @abstractmethod
    def find_by_patient_id(
        self,
        patient_id: UUID,
    ) -> list[Appointment]:
        """Retrieve all appointments belonging to a patient."""

    @abstractmethod
    def find_by_doctor_and_date(
        self,
        doctor_id: UUID,
        appointment_date: date,
        timezone_name: str,
    ) -> list[Appointment]:
        """Retrieve a doctor's appointments for a date in their timezone."""

    @abstractmethod
    def find_expiration_candidates(
        self,
        now: datetime,
    ) -> list[Appointment]:
        """Retrieve reserved, unchecked-in appointments whose start time has passed."""

    @abstractmethod
    def find_reserved_overlapping_period(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> list[Appointment]:
        """Retrieve reserved appointments overlapping a given period."""