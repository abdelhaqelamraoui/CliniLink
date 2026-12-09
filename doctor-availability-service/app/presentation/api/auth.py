"""Keycloak access tokens. The gateway validates and forwards them; this service
checks them again (signature, issuer, audience, expiry) and never trusts identity
headers.

- public reads (search, profile, slots, facilities) need no token;
- a doctor manages their own schedule; STAFF, ADMIN and SUPER_ADMIN manage every
  doctor;
- creating doctors and facilities and (de)activating doctors is for ADMIN and
  SUPER_ADMIN;
- /internal/v1 takes service-account tokens of the clients in INTERNAL_CLIENT_IDS.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.domain import errors

log = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False, description="Keycloak access token (JWT)")
STAFF_ROLES = frozenset({"STAFF", "ADMIN", "SUPER_ADMIN"})
ADMIN_ROLES = frozenset({"ADMIN", "SUPER_ADMIN"})
_jwks: jwt.PyJWKClient | None = None


class Unauthenticated(errors.DomainError):
    status = 401
    code = "UNAUTHENTICATED"


class AuthUnavailable(errors.DomainError):
    status = 503
    code = "AUTH_UNAVAILABLE"


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    roles: frozenset[str]
    client_id: str | None

    @property
    def is_staff(self) -> bool:
        return bool(self.roles & STAFF_ROLES)

    @property
    def is_admin(self) -> bool:
        return bool(self.roles & ADMIN_ROLES)

    def may_manage(self, doctor_id: uuid.UUID) -> bool:
        return self.is_staff or ("DOCTOR" in self.roles and self.user_id == doctor_id)


def decode(token: str) -> dict:
    global _jwks
    s = get_settings()
    if not s.auth_jwks_url:
        raise AuthUnavailable("token validation is not configured (AUTH_JWKS_URL)")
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
        raise AuthUnavailable("signing keys unavailable") from e
    except jwt.PyJWTError as e:
        log.info("access token rejected: %s", type(e).__name__)
        raise Unauthenticated("invalid token") from e


def current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None:
        raise Unauthenticated("missing bearer token")
    claims = decode(credentials.credentials)
    try:
        user_id = uuid.UUID(str(claims["sub"]))
    except (KeyError, ValueError) as e:
        raise Unauthenticated("token subject is not a user id") from e
    roles = (claims.get("realm_access") or {}).get("roles", [])
    return Principal(
        user_id, frozenset(str(r).upper() for r in roles), claims.get("azp")
    )


def optional_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal | None:
    return current_principal(credentials) if credentials is not None else None


def admin_principal(
    principal: Annotated[Principal, Depends(current_principal)],
) -> Principal:
    if not principal.is_admin:
        raise errors.Forbidden("ADMIN or SUPER_ADMIN only")
    return principal


def internal_caller(
    principal: Annotated[Principal, Depends(current_principal)],
) -> Principal:
    if (
        principal.client_id is None
        or principal.client_id not in get_settings().internal_clients
    ):
        raise Unauthenticated(
            "not a service account allowed to call internal endpoints"
        )
    return principal


def require_manage(principal: Principal, doctor_id: uuid.UUID) -> None:
    if not principal.may_manage(doctor_id):
        raise errors.Forbidden("only this doctor or staff may change this schedule")
