
from sqlalchemy.exc import IntegrityError

from app.application.exceptions.appointment_exceptions import (
    AppointmentSlotConflictError,
)


OVERLAPPING_APPOINTMENTS_CONSTRAINT = (
    "ex_appointments_no_overlapping_reserved_slots"
)

POSTGRES_EXCLUSION_VIOLATION = "23P01"


def raise_if_appointment_slot_conflict(
    error: IntegrityError,
) -> None:
    """Translate the specific PostgreSQL appointment overlap violation."""

    original_error = error.orig

    sqlstate = (
        getattr(original_error, "sqlstate", None)
        or getattr(original_error, "pgcode", None)
    )

    diagnostic = getattr(original_error, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)

    if (
        sqlstate == POSTGRES_EXCLUSION_VIOLATION
        and constraint_name == OVERLAPPING_APPOINTMENTS_CONSTRAINT
    ):
        raise AppointmentSlotConflictError(
            "The doctor already has an appointment during this period."
        ) from error
