"""Service-to-service guard for /internal/v1: a shared key in the X-Internal-Api-Key header."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends
from fastapi.security import APIKeyHeader

from src.domain.errors import UnauthenticatedError
from src.interfaces.api.dependencies import Container, get_container

internal_key_scheme = APIKeyHeader(
    name="X-Internal-Api-Key",
    scheme_name="InternalApiKey",
    auto_error=False,
    description=(
        "Shared secret between CliniLink services (env MS1_INTERNAL_API_KEY). "
        "Internal endpoints must never be reachable from the public network."
    ),
)


async def require_internal_key(
    provided: Annotated[str | None, Depends(internal_key_scheme)],
    container: Annotated[Container, Depends(get_container)],
) -> None:
    """Fails closed: no configured key means nobody gets in."""
    expected = container.internal_api_key
    if not expected or not provided:
        raise UnauthenticatedError("missing internal credentials")
    if not hmac.compare_digest(provided.encode(), expected.encode()):
        raise UnauthenticatedError("invalid internal credentials")
