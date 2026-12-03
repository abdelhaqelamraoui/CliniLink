
class AppointmentDomainError(Exception):
    """Base exception for appointment domain errors."""


class InvalidAppointmentTransitionError(AppointmentDomainError):
    """Raised when an appointment status transition is not allowed."""


class InvalidAppointmentTimeError(AppointmentDomainError):
    """Raised when an appointment time range is invalid."""


class AppointmentReschedulingError(AppointmentDomainError):
    """Raised when an appointment cannot be rescheduled."""


class InvalidAppointmentPriceError(AppointmentDomainError):
    """Raised when an appointment has an invalid price for its status."""


class AppointmentCancellationError(AppointmentDomainError):
    """Raised when an appointment cannot be cancelled."""
