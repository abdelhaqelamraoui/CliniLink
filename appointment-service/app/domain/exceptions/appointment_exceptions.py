"""Business rule violations. Each has the Problem Details ``code`` and HTTP status
the API answers with.
"""


class AppointmentDomainError(Exception):
    status_code = 409
    code = "APPOINTMENT_RULE_VIOLATED"


class InvalidAppointmentTransitionError(AppointmentDomainError):
    code = "INVALID_STATUS"


class InvalidAppointmentTimeError(AppointmentDomainError):
    status_code = 422
    code = "INVALID_TIME"


class AppointmentReschedulingError(AppointmentDomainError):
    code = "INVALID_STATUS"


class InvalidAppointmentPriceError(AppointmentDomainError):
    status_code = 422
    code = "INVALID_PRICE"


class AppointmentCancellationError(AppointmentDomainError):
    code = "INVALID_STATUS"


class AppointmentCheckInError(AppointmentDomainError):
    code = "CHECK_IN_NOT_ALLOWED"


class NoShowError(AppointmentDomainError):
    code = "NO_SHOW_NOT_ALLOWED"
