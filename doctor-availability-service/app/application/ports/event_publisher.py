from abc import ABC, abstractmethod

from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded


class EventPublisher(ABC):
    """Port for publishing domain events."""

    @abstractmethod
    def publish(self, event: DoctorAbsenceRecorded) -> None:
        """Publish a doctor absence recorded event."""
        raise NotImplementedError
