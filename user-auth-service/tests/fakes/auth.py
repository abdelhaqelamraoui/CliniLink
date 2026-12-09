"""Token validator double: token strings map to principals."""

from __future__ import annotations

from uuid import UUID

from src.application.auth import Principal
from src.domain.errors import IdentityProviderUnavailableError, UnauthenticatedError
from src.domain.value_objects import RoleName


class FakeTokenValidator:
    def __init__(self) -> None:
        self.principals: dict[str, Principal] = {}
        self.unavailable = False

    def add(self, token: str, principal: Principal) -> None:
        self.principals[token] = principal

    async def validate(self, token: str) -> Principal:
        if self.unavailable:
            raise IdentityProviderUnavailableError("signing keys unavailable")
        principal = self.principals.get(token)
        if principal is None:
            raise UnauthenticatedError("invalid token")
        return principal


def principal(
    user_id: UUID,
    *,
    email: str | None = "pauline@clinilink.test",
    email_verified: bool = True,
    first_name: str | None = "Pauline",
    last_name: str | None = "Martin",
    roles: frozenset[RoleName] = frozenset({RoleName.PATIENT}),
    client_id: str | None = "clinilink-web",
) -> Principal:
    return Principal(
        user_id=user_id,
        email=email,
        email_verified=email_verified,
        first_name=first_name,
        last_name=last_name,
        roles=roles,
        client_id=client_id,
    )
