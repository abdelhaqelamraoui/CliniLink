"""Keycloak access tokens, checked again here (signature, issuer, audience, expiry). The
author and the patient come from the token, never from the request body."""

import logging
import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.application.dto.viewer import Viewer
from app.application.exceptions.report_exceptions import UnavailableError
from app.config import get_settings
from app.errors import UnauthenticatedError

log = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False, description="Keycloak access token (JWT)")
_jwks: jwt.PyJWKClient | None = None


def decode(token: str) -> dict:
    global _jwks
    s = get_settings()
    if not s.auth_jwks_url:
        raise UnavailableError("token validation is not configured (AUTH_JWKS_URL)")
    if _jwks is None:
        _jwks = jwt.PyJWKClient(s.auth_jwks_url, cache_keys=True)
    try:
        key = _jwks.get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=s.auth_audience,
            issuer=s.auth_issuer,
            options={
                "require": ["exp", "iss", "sub", "aud"],
                "verify_iss": s.auth_issuer is not None,
            },
        )
    except jwt.PyJWKClientConnectionError as e:
        log.warning("signing keys unavailable: %s", e)
        raise UnavailableError("signing keys unavailable") from e
    except jwt.PyJWTError as e:
        log.info("access token rejected: %s", type(e).__name__)
        raise UnauthenticatedError("invalid token") from e


def current_viewer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Viewer:
    if credentials is None:
        raise UnauthenticatedError("missing bearer token")
    claims = decode(credentials.credentials)
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError) as e:
        raise UnauthenticatedError("token subject is not a user id") from e
    roles = (claims.get("realm_access") or {}).get("roles", [])
    return Viewer(user_id, frozenset(str(r).upper() for r in roles))


CurrentViewer = Annotated[Viewer, Depends(current_viewer)]
