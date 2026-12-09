"""Validates Keycloak access tokens. Every failure becomes ``UnauthenticatedError`` (401)."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

import jwt

from src.application.auth import Principal
from src.domain.errors import UnauthenticatedError
from src.domain.value_objects import RoleName
from src.infrastructure.security.jwks import JwksCache

logger = logging.getLogger(__name__)

_ALGORITHM = "RS256"
_REQUIRED_CLAIMS = ["exp", "iss", "sub", "aud"]
_CLINILINK_ROLES = {role.value for role in RoleName}


class JwtTokenValidator:
    def __init__(
        self, jwks: JwksCache, *, issuer: str, audience: str, leeway_seconds: int = 10
    ) -> None:
        self._jwks = jwks
        self._issuer = issuer
        self._audience = audience
        self._leeway = leeway_seconds

    async def validate(self, token: str) -> Principal:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as error:
            raise UnauthenticatedError("malformed token") from error
        if header.get("alg") != _ALGORITHM:
            raise UnauthenticatedError("unsupported signing algorithm")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise UnauthenticatedError("missing key id")

        key = await self._jwks.get_key(kid)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=[_ALGORITHM],
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": _REQUIRED_CLAIMS},
            )
        except jwt.PyJWTError as error:
            # The reason (expired, audience, issuer, signature...) is logged, never returned.
            logger.info("access token rejected: %s", type(error).__name__)
            raise UnauthenticatedError("invalid token") from error
        return self._principal(claims)

    @staticmethod
    def _principal(claims: dict[str, Any]) -> Principal:
        try:
            user_id = UUID(str(claims["sub"]))
        except ValueError as error:
            raise UnauthenticatedError("invalid subject") from error

        realm_access = claims.get("realm_access")
        raw_roles = realm_access.get("roles", []) if isinstance(realm_access, dict) else []
        roles = frozenset(
            RoleName(role)
            for role in raw_roles
            if isinstance(role, str) and role in _CLINILINK_ROLES
        )

        def text(name: str) -> str | None:
            value = claims.get(name)
            return value.strip() if isinstance(value, str) and value.strip() else None

        email = text("email")
        return Principal(
            user_id=user_id,
            email=email.lower() if email else None,
            email_verified=claims.get("email_verified") is True,
            first_name=text("given_name"),
            last_name=text("family_name"),
            roles=roles,
            client_id=text("azp"),
        )
