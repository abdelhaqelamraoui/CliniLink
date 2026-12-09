from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.application.events import event_type
from app.application.interfaces.unit_of_work import UnitOfWork
from app.domain.entities.appointment import Appointment
from app.infrastructure.persistence.appointment_model import (
    OutboxModel,
    ProcessedEventModel,
)
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)

PRODUCER = "appointment-service"


class SqlAlchemyUnitOfWork(UnitOfWork):
    """SQLAlchemy implementation of the application Unit of Work."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.appointment_repository = SqlAlchemyAppointmentRepository(session)

    def record_event(
        self,
        routing_key: str,
        appointment: Appointment,
        payload: dict,
        correlation_id: str | None = None,
    ) -> None:
        event_id = uuid4()
        self.session.add(
            OutboxModel(
                event_id=event_id,
                routing_key=routing_key,
                envelope={
                    "event_id": str(event_id),
                    "event_type": event_type(routing_key),
                    "event_version": 1,
                    "aggregate_id": str(appointment.id),
                    "aggregate_version": appointment.version,
                    "occurred_at": datetime.now(UTC).isoformat(),
                    "correlation_id": correlation_id or str(event_id),
                    "producer": PRODUCER,
                    "payload": payload,
                },
            )
        )

    def first_delivery(self, event_id: UUID) -> bool:
        if self.session.get(ProcessedEventModel, event_id) is not None:
            return False
        self.session.add(ProcessedEventModel(event_id=event_id))
        return True

    def commit(self) -> None:
        """Commit the current database transaction."""
        self.session.commit()

    def rollback(self) -> None:
        """Roll back the current database transaction."""
        self.session.rollback()
