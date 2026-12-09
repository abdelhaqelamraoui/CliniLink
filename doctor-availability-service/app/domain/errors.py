"""Business errors. The API turns each one into a Problem Details answer with its
code.
"""


class DomainError(Exception):
    status = 400
    code = "BAD_REQUEST"

    def __init__(self, detail: str, **extra: object) -> None:
        super().__init__(detail)
        self.detail = detail
        self.extra = extra


class NotFound(DomainError):
    status = 404
    code = "NOT_FOUND"


class DoctorNotFound(NotFound):
    code = "DOCTOR_NOT_FOUND"


class FacilityNotFound(NotFound):
    code = "FACILITY_NOT_FOUND"


class AbsenceNotFound(NotFound):
    code = "ABSENCE_NOT_FOUND"


class Forbidden(DomainError):
    status = 403
    code = "FORBIDDEN"


class Conflict(DomainError):
    status = 409
    code = "CONFLICT"


class DoctorAlreadyExists(Conflict):
    code = "DOCTOR_ALREADY_EXISTS"


class WorkingHoursConflict(Conflict):
    code = "WORKING_HOURS_CONFLICT"


class AbsenceOverlap(Conflict):
    code = "ABSENCE_OVERLAP"


class InvalidInput(DomainError):
    status = 422
    code = "VALIDATION_FAILED"
