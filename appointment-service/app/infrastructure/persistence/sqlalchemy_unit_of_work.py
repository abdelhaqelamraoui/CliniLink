from sqlalchemy.orm import Session

from app.application.interfaces.unit_of_work import UnitOfWork
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)
from app.infrastructure.persistence.availability_change_operation_repository_impl import (
    SqlAlchemyAvailabilityChangeOperationRepository,
)
from app.infrastructure.persistence.availability_request_repository_impl import (
    SqlAlchemyAvailabilityRequestRepository,
)
from app.infrastructure.persistence.idempotency_repository_impl import (
    SqlAlchemyIdempotencyRepository,
)
from app.infrastructure.persistence.outbox_repository_impl import (
    SqlAlchemyOutboxRepository,
)


class SqlAlchemyUnitOfWork(UnitOfWork):
    """SQLAlchemy implementation of the application Unit of Work."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.appointment_repository = SqlAlchemyAppointmentRepository(session)
        self.availability_change_operation_repository = (
            SqlAlchemyAvailabilityChangeOperationRepository(session)
        )
        self.availability_request_repository = (
            SqlAlchemyAvailabilityRequestRepository(session)
        )
        self.idempotency_repository = SqlAlchemyIdempotencyRepository(session)
        self.outbox_repository = SqlAlchemyOutboxRepository(session)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()