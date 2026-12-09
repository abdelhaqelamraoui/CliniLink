"""JWT validation against Keycloak's JWKS, and the routes that need no token.

The gateway checks signature, issuer, audience and expiration only. Roles, ownership and every
other authorization rule stay in the services, which also receive the token.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable
from typing import Any

import httpx
import jwt

from app.problems import GatewayError

logger = logging.getLogger(__name__)

_ALGORITHMS = ["RS256"]
_REQUIRED_CLAIMS = ["exp", "iss", "aud", "sub"]
# An unknown key id triggers a JWKS refresh (key rotation), at most this often.
_JWKS_MIN_REFRESH_SECONDS = 10.0

# ---- public routes (paths relative to /api/v1) ----

_READ = frozenset({"GET", "HEAD"})
_DOCTOR_ID = r"(?!me(?:/|$))[^/]+"  # /doctors/me/... is the caller's own data: never public

_PUBLIC_HTTP_ROUTES: tuple[tuple[frozenset[str], re.Pattern[str]], ...] = (
    # Registration and login (redirects to Keycloak)
    (_READ, re.compile(r"/auth/(?:login|register)")),
    (frozenset({"POST"}), re.compile(r"/auth/register")),
    # Doctor search, details, availability and ratings
    (_READ, re.compile(r"/doctors")),
    (_READ, re.compile(rf"/doctors/{_DOCTOR_ID}")),
    (_READ, re.compile(rf"/doctors/{_DOCTOR_ID}/(?:availability|slots|ratings)")),
    # Facility (location) information shown with the doctors
    (_READ, re.compile(r"/facilities(?:/[^/]+)?")),
    # Rooms, equipment and labs (names shown on waiting-room screens and the queue board)
    (_READ, re.compile(r"/resources(?:/[^/]+)?")),
)
# Live queues: anonymized snapshots, so waiting-room screens can connect without a login.
_PUBLIC_WEBSOCKET_ROUTES: tuple[re.Pattern[str], ...] = (
    re.compile(r"/ws/queues/(?:doctors|resources)/[^/]+"),
)


def is_public(method: str, path: str, *, websocket: bool = False) -> bool:
    if websocket:
        return any(pattern.fullmatch(path) for pattern in _PUBLIC_WEBSOCKET_ROUTES)
    method = method.upper()
    return any(
        method in methods and pattern.fullmatch(path) for methods, pattern in _PUBLIC_HTTP_ROUTES
    )


# ---- errors ----


def _missing_token() -> GatewayError:
    return GatewayError(
        401,
        "UNAUTHENTICATED",
        "An access token is required.",
        headers={"WWW-Authenticate": 'Bearer realm="clinilink"'},
    )


def _invalid_token(detail: str = "The access token is invalid.") -> GatewayError:
    return GatewayError(
        401,
        "UNAUTHENTICATED",
        detail,
        headers={"WWW-Authenticate": 'Bearer realm="clinilink", error="invalid_token"'},
    )


def _identity_provider_unavailable() -> GatewayError:
    return GatewayError(
        503,
        "IDENTITY_PROVIDER_UNAVAILABLE",
        "The access token cannot be verified right now. Try again later.",
    )


class JwksUnavailableError(Exception):
    """The JWKS document could not be fetched or read."""


# ---- JWKS ----


class JwksCache:
    """Keycloak's signing keys, cached for ``ttl_seconds`` and refreshed on an unknown key id."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        url: str,
        ttl_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._url = url
        self._ttl = ttl_seconds
        self._clock = clock
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None
        self._lock = asyncio.Lock()

    async def get_key(self, kid: str) -> Any:
        now = self._clock()
        age = None if self._fetched_at is None else now - self._fetched_at
        stale = age is None or age >= self._ttl
        unknown = kid not in self._keys and (age is None or age >= _JWKS_MIN_REFRESH_SECONDS)
        if stale or unknown:
            try:
                await self.refresh()
            except JwksUnavailableError:
                # Keep serving cached keys while Keycloak is unreachable.
                if kid not in self._keys:
                    raise _identity_provider_unavailable() from None
        key = self._keys.get(kid)
        if key is None:
            raise _invalid_token()
        return key

    async def refresh(self) -> None:
        requested_at = self._clock()
        async with self._lock:
            if self._fetched_at is not None and self._fetched_at >= requested_at:
                return  # another request refreshed while this one waited
            try:
                response = await self._client.get(self._url)
                response.raise_for_status()
                document = response.json()
            except (httpx.HTTPError, ValueError) as error:
                logger.warning("JWKS fetch failed: %s", type(error).__name__)
                raise JwksUnavailableError from error

            keys: dict[str, Any] = {}
            for jwk in document.get("keys", []) if isinstance(document, dict) else []:
                kid = jwk.get("kid") if isinstance(jwk, dict) else None
                if not kid or jwk.get("use", "sig") != "sig":
                    continue  # Keycloak also publishes an encryption key
                try:
                    keys[kid] = jwt.PyJWK(jwk).key
                except jwt.PyJWTError:
                    continue
            self._keys = keys
            self._fetched_at = self._clock()

    async def ensure_loaded(self) -> bool:
        """True when signing keys are available (fetching them once if needed)."""
        if self._fetched_at is not None and self._keys:
            return True
        try:
            await self.refresh()
        except JwksUnavailableError:
            return False
        return bool(self._keys)


# ---- tokens ----


class TokenValidator:
    def __init__(self, jwks: JwksCache, *, issuer: str, audience: str, leeway_seconds: int) -> None:
        self._jwks = jwks
        self._issuer = issuer
        self._audience = audience
        self._leeway = leeway_seconds

    async def validate(self, token: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise _invalid_token() from None
        if header.get("alg") not in _ALGORITHMS:
            raise _invalid_token()
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise _invalid_token()

        key = await self._jwks.get_key(kid)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=_ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": _REQUIRED_CLAIMS},
            )
        except jwt.ExpiredSignatureError:
            raise _invalid_token("The access token has expired.") from None
        except jwt.PyJWTError as error:
            # The reason (audience, issuer, signature...) is logged, never the token itself.
            logger.info("access token rejected: %s", type(error).__name__)
            raise _invalid_token() from None
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise _invalid_token()
        return claims


def bearer_token(authorization: str | None) -> str | None:
    """The token of an ``Authorization: Bearer <token>`` header; None when absent or malformed."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    return token if scheme.lower() == "bearer" and token else None


async def authenticate(
    validator: TokenValidator, authorization: str | None, *, public: bool
) -> dict[str, Any] | None:
    """The token's claims, or None for an anonymous call to a public route.

    Protected route: a missing, malformed, invalid or expired token is a 401.
    Public route: no token is needed, and a bad one is ignored (the caller is treated as anonymous),
    so an expired session never breaks doctor search.
    """
    if authorization is None:
        if public:
            return None
        raise _missing_token()
    token = bearer_token(authorization)
    try:
        if token is None:
            raise _invalid_token()
        return await validator.validate(token)
    except GatewayError as error:
        if public and error.status == 401:
            return None
        raise
