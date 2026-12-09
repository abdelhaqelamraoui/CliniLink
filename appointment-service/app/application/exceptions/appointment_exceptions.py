
class AppointmentNotFoundError(Exception):
    """Raised when an appointment cannot be found."""


class AppointmentSlotConflictError(Exception):
    """Raised when a doctor already has an appointment in the requested period."""
