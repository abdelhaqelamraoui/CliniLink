"""Keycloak access tokens on the REST API.

The API gateway validates the token and forwards it; this service checks it again (signature,
issuer, audience, expiry) and takes the user and roles from it. It never trusts identity headers."""

import asyncio
import logging
import uuid
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings

log = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False, description="Keycloak access token (JWT)")
STAFF_ROLES = frozenset({"STAFF", "ADMIN", "SUPER_ADMIN"})
_jwks: jwt.PyJWKClient | None = None


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    roles: frozenset[str]

    @property
    def is_staff(self) -> bool:
        return bool(self.roles & STAFF_ROLES)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


async def _claims(token: str) -> dict:
    global _jwks
    s = get_settings()
    if not s.auth_jwks_url:
        raise HTTPException(503, "token validation is not configured (AUTH_JWKS_URL)")
    if _jwks is None:
        _jwks = jwt.PyJWKClient(s.auth_jwks_url, cache_keys=True)
    try:
        key = (await asyncio.to_thread(_jwks.get_signing_key_from_jwt, token)).key
        return jwt.decode(
            token, key, algorithms=["RS256"], audience=s.auth_audience, issuer=s.auth_issuer,
            options={"require": ["exp", "iss", "sub", "aud"], "verify_iss": s.auth_issuer is not None},
        )
    except jwt.PyJWKClientConnectionError as e:
        log.warning("signing keys unavailable: %s", e)
        raise HTTPException(503, "signing keys unavailable") from e
    except jwt.PyJWTError as e:
        log.info("access token rejected: %s", type(e).__name__)
        raise _unauthorized("invalid token") from e


async def current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None:
        raise _unauthorized("missing bearer token")
    claims = await _claims(credentials.credentials)
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError) as e:
        raise _unauthorized("token subject is not a user id") from e
    roles = (claims.get("realm_access") or {}).get("roles", [])
    return Principal(user_id=user_id, roles=frozenset(str(r).upper() for r in roles))


async def staff_principal(principal: Annotated[Principal, Depends(current_principal)]) -> Principal:
    if not principal.is_staff:
        raise HTTPException(403, "staff only")
    return principal
