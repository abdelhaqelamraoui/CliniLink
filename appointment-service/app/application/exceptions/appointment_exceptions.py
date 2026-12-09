class ApplicationError(Exception):
    status_code = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str = "", **extra: object) -> None:
        super().__init__(message)
        self.extra = extra


class AppointmentNotFoundError(ApplicationError):
    """Raised when an appointment cannot be found (or the caller may not see it)."""

    status_code = 404
    code = "APPOINTMENT_NOT_FOUND"


class AccessDeniedError(ApplicationError):
    status_code = 403
    code = "FORBIDDEN"


class SlotTakenError(ApplicationError):
    """Another active appointment already holds this doctor's slot."""

    status_code = 409
    code = "SLOT_TAKEN"


class NoticeTooShortError(ApplicationError):
    """Patients cannot cancel or move an appointment this close to its start."""

    status_code = 409
    code = "NOTICE_TOO_SHORT"


class IdempotencyKeyReusedError(ApplicationError):
    status_code = 422
    code = "IDEMPOTENCY_KEY_REUSED"
