from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.entities.appointment import Appointment


class AppointmentRepository(ABC):
    """Contract for appointment persistence operations."""

    @abstractmethod
    def get_by_id(
        self, appointment_id: UUID, *, for_update: bool = False
    ) -> Appointment | None:
        """Retrieve an appointment by its ID; ``for_update`` locks the row until
        commit.
        """

    @abstractmethod
    def get_by_idempotency_key(self, patient_id: UUID, key: str) -> Appointment | None:
        """The appointment a patient booked with this Idempotency-Key, if any."""

    @abstractmethod
    def add(self, appointment: Appointment, idempotency_key: str | None = None) -> None:
        """Insert a new appointment. Raises SlotTakenError when another active
        appointment holds the same doctor and start time.
        """

    @abstractmethod
    def save(self, appointment: Appointment) -> None:
        """Write the changes of an existing appointment. Raises SlotTakenError as
        above.
        """

    @abstractmethod
    def find_by_patient_id(self, patient_id: UUID) -> list[Appointment]:
        """All appointments of a patient, newest first."""

    @abstractmethod
    def find_by_doctor_between(
        self, doctor_id: UUID, start: datetime, end: datetime
    ) -> list[Appointment]:
        """A doctor's appointments starting in [start, end), in start order."""

    @abstractmethod
    def find_late_candidates(self, now: datetime) -> list[Appointment]:
        """CONFIRMED appointments that have started (the late rule decides)."""

    @abstractmethod
    def find_unfinished_candidates(self, before: datetime) -> list[Appointment]:
        """CHECKED_IN appointments that ended before ``before``."""

    @abstractmethod
    def find_active_for_doctor_between(
        self, doctor_id: UUID, start: datetime, end: datetime
    ) -> list[Appointment]:
        """CONFIRMED and CHECKED_IN appointments of a doctor starting in [start,
        end).
        """

    @abstractmethod
    def count_by_status_between(self, start: datetime, end: datetime) -> dict[str, int]:
        """How many appointments starting in [start, end) are in each status (all
        doctors).
        """
