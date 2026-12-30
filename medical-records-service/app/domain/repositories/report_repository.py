from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.medical_report import MedicalReport


class ReportRepository(ABC):
    """Contract for medical report persistence operations."""

    @abstractmethod
    def get_by_id(self, report_id: UUID) -> MedicalReport | None:
        """Retrieve a report by its ID."""

    @abstractmethod
    def exists_for_appointment(self, appointment_id: UUID) -> bool:
        """Whether this consultation already has a report."""

    @abstractmethod
    def add(self, report: MedicalReport) -> None:
        """Insert a new report. Raises ReportExistsError when another one was written for the
        same appointment meanwhile."""

    @abstractmethod
    def find_by_patient_id(self, patient_id: UUID) -> list[MedicalReport]:
        """All reports of a patient, latest visit first."""

    @abstractmethod
    def find_by_doctor_id(self, doctor_id: UUID) -> list[MedicalReport]:
        """All reports written by a doctor, latest visit first."""
