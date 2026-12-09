from enum import StrEnum


class AppointmentStatus(StrEnum):
    """Statuses from the event contracts (shared/events/event-catalog.md, decided
    2026-12-09).
    """

    CONFIRMED = "CONFIRMED"
    CHECKED_IN = "CHECKED_IN"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    AUTO_CANCELLED_LATE = "AUTO_CANCELLED_LATE"
    CANCELLED_DOCTOR_ABSENT = "CANCELLED_DOCTOR_ABSENT"
    NO_SHOW = "NO_SHOW"
    EXPIRED = "EXPIRED"


# Appointments that still hold their slot.
ACTIVE_STATUSES = frozenset({AppointmentStatus.CONFIRMED, AppointmentStatus.CHECKED_IN})
