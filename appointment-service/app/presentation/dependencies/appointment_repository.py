
from fastapi import Depends
from sqlalchemy.orm import Session

from app.domain.repositories.appointment_repository import (
    AppointmentRepository,
)
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)
from app.infrastructure.persistence.database import get_db


def get_appointment_repository(
    session: Session = Depends(get_db),
) -> AppointmentRepository:
    """Provide an appointment repository for read operations."""

    return SqlAlchemyAppointmentRepository(session)
