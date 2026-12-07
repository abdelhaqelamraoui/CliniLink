from datetime import datetime

from app.application.interfaces.unit_of_work import UnitOfWork


class ExpireAppointmentsUseCase:
    """Handle automatic expiration of overdue appointments."""

    def __init__(
        self,
        unit_of_work: UnitOfWork,
    ) -> None:
        self.unit_of_work = unit_of_work

    def execute(self, now: datetime) -> int:
        """Expire overdue appointments in a single transaction."""

        try:
            candidates = (
                self.unit_of_work.appointment_repository
                .find_expiration_candidates(now)
            )

            expired_count = 0

            for appointment in candidates:
                expired = appointment.expire_if_overdue(now)

                if expired:
                    self.unit_of_work.appointment_repository.save(
                        appointment
                    )
                    expired_count += 1

            self.unit_of_work.commit()
            return expired_count

        except Exception:
            self.unit_of_work.rollback()
            raise
