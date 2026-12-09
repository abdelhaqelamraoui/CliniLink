from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import AppointmentRepository


class UnitOfWork(ABC):
    """One database transaction: appointment changes, the events they publish
    (outbox) and the events already consumed (inbox) commit or roll back together.
    """

    appointment_repository: AppointmentRepository

    @abstractmethod
    def record_event(
        self,
        routing_key: str,
        appointment: Appointment,
        payload: dict,
        correlation_id: str | None = None,
    ) -> None:
        """Add an appointment.* event to the outbox; the relay publishes it after
        commit.
        """

    @abstractmethod
    def first_delivery(self, event_id: UUID) -> bool:
        """Remember a consumed event. False when it was already processed."""

    @abstractmethod
    def commit(self) -> None:
        """Commit the current transaction."""

    @abstractmethod
    def rollback(self) -> None:
        """Roll back the current transaction."""
