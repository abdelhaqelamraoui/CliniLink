"""Service-to-service guard for /internal/v1.

A caller proves it is a CliniLink service in one of two ways:

- **A service-account token** (preferred): a Keycloak access token obtained with the
  client-credentials grant by a client listed in ``INTERNAL_CLIENT_IDS``. The token is validated
  like any other (signature, issuer, audience ``clinilink-api``, expiry); its ``azp`` claim names
  the calling service. User tokens are refused, whatever their roles.
- **The shared key** in the ``X-Internal-Api-Key`` header, for manual and operational use.
"""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials

from src.domain.errors import UnauthenticatedError
from src.interfaces.api.dependencies import Container, bearer_scheme, get_container

internal_key_scheme = APIKeyHeader(
    name="X-Internal-Api-Key",
    scheme_name="InternalApiKey",
    auto_error=False,
    description=(
        "Shared secret between CliniLink services (env MS1_INTERNAL_API_KEY), for manual use. "
        "Services send a service-account token instead. "
        "Internal endpoints must never be reachable from the public network."
    ),
)


async def require_internal_caller(
    provided: Annotated[str | None, Depends(internal_key_scheme)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    container: Annotated[Container, Depends(get_container)],
) -> None:
    """Fails closed: with no configured key and no allowed client, nobody gets in."""
    if credentials is not None:
        principal = await container.token_validator.validate(credentials.credentials)
        if principal.client_id is None or principal.client_id not in container.internal_client_ids:
            raise UnauthenticatedError("not a service account allowed to call internal endpoints")
        return

    expected = container.internal_api_key
    if not expected or not provided:
        raise UnauthenticatedError("missing internal credentials")
    if not hmac.compare_digest(provided.encode(), expected.encode()):
        raise UnauthenticatedError("invalid internal credentials")
