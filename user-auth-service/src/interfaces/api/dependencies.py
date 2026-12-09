from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import uuid4

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.application.auth import Principal, SessionRevoker, TokenValidator
from src.application.auth_redirect import AuthRedirectService
from src.application.authorization import authorize
from src.application.identity import IdentityProvider
from src.application.ports import UnitOfWork
from src.domain.errors import UnauthenticatedError
from src.domain.role import Role
from src.domain.value_objects import Actor, Permission, RoleName


def _utc_now() -> datetime:
    return datetime.now(UTC)


async def _no_close() -> None:
    return None


@dataclass
class Container:
    uow_factory: Callable[[], UnitOfWork]
    token_validator: TokenValidator
    check_database: Callable[[], Awaitable[None]]
    clock: Callable[[], datetime] = _utc_now
    close: Callable[[], Awaitable[None]] = field(default=_no_close)
    identity: IdentityProvider | None = None
    # Empty policy = nobody is allowed anything (deny by default).
    policy: Mapping[RoleName, Role] = field(default_factory=dict)
    internal_api_key: str | None = None
    # Keycloak clients whose service-account tokens may call /internal/v1.
    internal_client_ids: frozenset[str] = frozenset()
    session_revoker: SessionRevoker | None = None
    auth_redirects: AuthRedirectService | None = None
    logout_client_ids: frozenset[str] = frozenset({"clinilink-web"})


bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="KeycloakBearer",
    bearerFormat="JWT",
    description=(
        "Keycloak access token for realm `clinilink` (audience `clinilink-api`). "
        "In development, get one from the `clinilink-dev-tools` client "
        "(see keycloak/README.md) and paste it here without the word Bearer."
    ),
)


def get_container(request: Request) -> Container:
    container = getattr(request.app.state, "container", None)
    if container is None:
        raise RuntimeError("the application container is not initialised")
    return cast(Container, container)


def get_correlation_id(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or uuid4())


async def get_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    container: Annotated[Container, Depends(get_container)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthenticatedError("missing bearer token")
    return await container.token_validator.validate(credentials.credentials)


def get_identity(container: Annotated[Container, Depends(get_container)]) -> IdentityProvider:
    if container.identity is None:
        raise RuntimeError("no identity provider is configured")
    return container.identity


def require_permission(code: str) -> Callable[..., Awaitable[Actor]]:
    """Dependency factory: resolves to the acting account if it holds ``code``, else 403."""
    permission = Permission(code)

    async def dependency(
        principal: Annotated[Principal, Depends(get_principal)],
        container: Annotated[Container, Depends(get_container)],
    ) -> Actor:
        return await authorize(container.uow_factory, container.policy, principal, permission)

    return dependency
