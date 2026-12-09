"""Keycloak access tokens. The gateway validates and forwards them; this service
checks them again (signature, issuer, audience, expiry) and never trusts identity
headers. The patient, the doctor and the canceller come from the token, never from
the request body.

/internal/v1 takes service-account tokens of the clients in INTERNAL_CLIENT_IDS.
"""

import logging
import uuid
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import (
    AccessDeniedError,
    ApplicationError,
)
from app.config import get_settings

log = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False, description="Keycloak access token (JWT)")
_jwks: jwt.PyJWKClient | None = None


class UnauthenticatedError(ApplicationError):
    status_code = 401
    code = "UNAUTHENTICATED"


class AuthUnavailableError(ApplicationError):
    status_code = 503
    code = "AUTH_UNAVAILABLE"


def decode(token: str) -> dict:
    global _jwks
    s = get_settings()
    if not s.auth_jwks_url:
        raise AuthUnavailableError("token validation is not configured (AUTH_JWKS_URL)")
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
        raise AuthUnavailableError("signing keys unavailable") from e
    except jwt.PyJWTError as e:
        log.info("access token rejected: %s", type(e).__name__)
        raise UnauthenticatedError("invalid token") from e


def _claims(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if credentials is None:
        raise UnauthenticatedError("missing bearer token")
    return decode(credentials.credentials)


def current_viewer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Viewer:
    claims = _claims(credentials)
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError) as e:
        raise UnauthenticatedError("token subject is not a user id") from e
    roles = (claims.get("realm_access") or {}).get("roles", [])
    name = claims.get("name") or " ".join(
        p for p in (claims.get("given_name"), claims.get("family_name")) if p
    )
    return Viewer(user_id, frozenset(str(r).upper() for r in roles), str(name or ""))


def internal_caller(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    client_id = _claims(credentials).get("azp")
    if client_id not in get_settings().internal_clients:
        raise UnauthenticatedError(
            "not a service account allowed to call internal endpoints"
        )
    return client_id


def require_patient(viewer: Viewer) -> None:
    if not viewer.is_patient:
        raise AccessDeniedError("Only patients can book appointments.")
