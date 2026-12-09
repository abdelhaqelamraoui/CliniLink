from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.absence import Absence
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded


class AbsenceRepository(ABC):
    """Port for storing and retrieving doctor absences."""

    @abstractmethod
    def get_by_id(self, doctor_id: UUID, absence_id: UUID) -> Absence | None:
        """Retrieve an absence belonging to a doctor."""
        raise NotImplementedError

    @abstractmethod
    def list_by_doctor(self, doctor_id: UUID) -> list[Absence]:
        """Retrieve all absences belonging to a doctor."""
        raise NotImplementedError

    @abstractmethod
    def save(self, doctor_id: UUID, absence: Absence) -> None:
        """Persist an absence for a doctor."""
        raise NotImplementedError

    @abstractmethod
    def record_with_event(
        self,
        doctor_id: UUID,
        absence: Absence,
        event: DoctorAbsenceRecorded,
        correlation_id: UUID,
    ) -> None:
        """Atomically persist an absence and its corresponding outbox event."""
        raise NotImplementedError
