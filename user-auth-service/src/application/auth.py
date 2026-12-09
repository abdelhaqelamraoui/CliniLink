"""Authenticated caller and token-related ports, as the application layer sees them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.domain.value_objects import RoleName


@dataclass(frozen=True, slots=True)
class Principal:
    """Facts taken from a VALIDATED access token. ``user_id`` is the Keycloak ``sub``."""

    user_id: UUID
    email: str | None
    email_verified: bool
    first_name: str | None
    last_name: str | None
    roles: frozenset[RoleName]  # CliniLink roles only; other realm roles are dropped
    # The Keycloak client the token was issued to (``azp``). For a service account
    # (client-credentials grant) this names the calling service.
    client_id: str | None = None


class TokenValidator(Protocol):
    async def validate(self, token: str) -> Principal:
        """Raises ``UnauthenticatedError`` (401) or ``IdentityProviderUnavailableError`` (503)."""
        ...


class SessionRevoker(Protocol):
    async def revoke(self, *, client_id: str, refresh_token: str) -> None:
        """End the identity-provider session behind a refresh token.

        An already ended session counts as success. Raises ``IdentityProviderUnavailableError``.
        """
        ...
