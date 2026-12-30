class ApplicationError(Exception):
    status_code = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str = "", **extra: object) -> None:
        super().__init__(message)
        self.extra = extra


class AccessDeniedError(ApplicationError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(ApplicationError):
    """Raised when something cannot be found, or the caller may not see it."""

    status_code = 404
    code = "NOT_FOUND"


class UnavailableError(ApplicationError):
    """Another service needed for the answer cannot be reached."""

    status_code = 503
    code = "SERVICE_UNAVAILABLE"
