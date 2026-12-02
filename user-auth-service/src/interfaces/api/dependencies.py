"""FastAPI dependencies. ``Depends`` is the composition root: everything comes from the Container."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import uuid4

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.application.auth import Principal, TokenValidator
from src.application.ports import UnitOfWork
from src.domain.errors import UnauthenticatedError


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


bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="KeycloakBearer",
    bearerFormat="JWT",
    description=(
        "Keycloak access token for realm `clinilink` (audience `clinilink-api`). "
        "In development, get one from the `clinilink-dev-tools` client "
        "(see infra/keycloak/README.md) and paste it here without the word Bearer."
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
