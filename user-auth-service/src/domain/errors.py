from __future__ import annotations


class DomainError(Exception):
    code: str = "VALIDATION_FAILED"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidValue(DomainError):
    """A value object or a command argument violates an invariant."""

    code = "VALIDATION_FAILED"

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason


class InvalidStateTransition(DomainError):
    code = "VALIDATION_FAILED"


class EmailAlreadyRegistered(DomainError):
    code = "EMAIL_ALREADY_REGISTERED"


class ProfileAlreadyExists(DomainError):
    code = "PROFILE_ALREADY_EXISTS"


class UserNotFound(DomainError):
    code = "USER_NOT_FOUND"


class ForbiddenOperation(DomainError):
    code = "FORBIDDEN"


class RoleNotAssignable(DomainError):
    code = "ROLE_NOT_ASSIGNABLE"


class AccountDeactivated(DomainError):
    code = "ACCOUNT_DEACTIVATED"


class VersionConflict(DomainError):
    code = "VERSION_CONFLICT"