
from sqlalchemy.orm import Session

from app.application.interfaces.unit_of_work import UnitOfWork
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)


class SqlAlchemyUnitOfWork(UnitOfWork):
    """SQLAlchemy implementation of the application Unit of Work."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.appointment_repository = SqlAlchemyAppointmentRepository(
            session
        )

    def commit(self) -> None:
        """Commit the current database transaction."""
        self.session.commit()

    def rollback(self) -> None:
        """Roll back the current database transaction."""
        self.session.rollback()
