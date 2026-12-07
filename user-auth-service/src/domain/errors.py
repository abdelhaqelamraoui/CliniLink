from __future__ import annotations


class DomainError(Exception):
    code: str = "VALIDATION_FAILED"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidValueError(DomainError):
    """A value object or a command argument violates an invariant."""

    code = "VALIDATION_FAILED"

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason


class InvalidStateTransitionError(DomainError):
    code = "VALIDATION_FAILED"


class EmailAlreadyRegisteredError(DomainError):
    code = "EMAIL_ALREADY_REGISTERED"


class ProfileAlreadyExistsError(DomainError):
    code = "PROFILE_ALREADY_EXISTS"


class UserNotFoundError(DomainError):
    code = "USER_NOT_FOUND"


class ForbiddenOperationError(DomainError):
    code = "FORBIDDEN"


class RoleNotAssignableError(DomainError):
    code = "ROLE_NOT_ASSIGNABLE"


class AccountDeactivatedError(DomainError):
    code = "ACCOUNT_DEACTIVATED"


class VersionConflictError(DomainError):
    code = "VERSION_CONFLICT"


class IdentityProviderUnavailableError(DomainError):
    """Keycloak is unreachable, rejected our credentials, or answered unexpectedly (HTTP 503)."""

    code = "IDENTITY_PROVIDER_UNAVAILABLE"


class UnauthenticatedError(DomainError):
    """Missing, malformed, expired or otherwise invalid access token (HTTP 401)."""

    code = "UNAUTHENTICATED"


class IdempotencyKeyReusedError(DomainError):
    """The same Idempotency-Key was sent with a different request (HTTP 422)."""

    code = "IDEMPOTENCY_KEY_REUSED"


class RequestInProgressError(DomainError):
    """The same request is still being processed under this Idempotency-Key (HTTP 409)."""

    code = "REQUEST_IN_PROGRESS"


class LastSuperAdminError(DomainError):
    """The change would leave the system without an active SUPER_ADMIN (HTTP 409)."""

    code = "LAST_SUPER_ADMIN"
