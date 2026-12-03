
from datetime import datetime

from app.domain.entities.appointment import Appointment
from app.domain.repositories.appointment_repository import AppointmentRepository


class ExpireAppointmentsUseCase:
    """Handle automatic expiration of overdue appointments."""

    def __init__(
        self,
        appointment_repository: AppointmentRepository,
    ) -> None:
        self.appointment_repository = appointment_repository

    def execute(self, now: datetime) -> int:
        """Expire overdue appointments and return the number expired."""

        candidates = self.appointment_repository.find_expiration_candidates(
            now
        )

        expired_count = 0

        for appointment in candidates:
            expired = appointment.expire_if_overdue(now)

            if expired:
                self.appointment_repository.save(appointment)
                expired_count += 1

        return expired_count
