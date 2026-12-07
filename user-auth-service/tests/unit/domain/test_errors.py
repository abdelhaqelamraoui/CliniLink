from __future__ import annotations

from src.domain.errors import DomainError

CONTRACT_CODES = {
    "VALIDATION_FAILED",
    "EMAIL_ALREADY_REGISTERED",
    "PROFILE_ALREADY_EXISTS",
    "USER_NOT_FOUND",
    "FORBIDDEN",
    "ROLE_NOT_ASSIGNABLE",
    "ACCOUNT_DEACTIVATED",
    "VERSION_CONFLICT",
    "IDENTITY_PROVIDER_UNAVAILABLE",
    "UNAUTHENTICATED",
    "IDEMPOTENCY_KEY_REUSED",
    "REQUEST_IN_PROGRESS",
    "LAST_SUPER_ADMIN",
}


def test_every_domain_error_uses_a_code_from_the_contract() -> None:
    subclasses = DomainError.__subclasses__()
    assert subclasses
    assert {error.code for error in subclasses} <= CONTRACT_CODES
