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
    roles: frozenset[RoleName]


class TokenValidator(Protocol):
    async def validate(self, token: str) -> Principal:
        """Raises ``Unauthenticated`` (401) or ``IdentityProviderUnavailable`` (503)."""
        ...
