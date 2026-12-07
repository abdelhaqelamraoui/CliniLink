"""Cached JWKS: signing keys of the identity provider.

* keys are cached for ``ttl_seconds``;
* an unknown ``kid`` triggers a refresh at most once per ``min_refresh_interval_seconds``;
* when a refresh fails, cached (even expired) keys keep being used;
* with no cached keys and an unreachable provider: IdentityProviderUnavailableError.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import Any

import httpx
import jwt
from jwt.algorithms import RSAAlgorithm

from src.domain.errors import IdentityProviderUnavailableError, UnauthenticatedError

logger = logging.getLogger(__name__)


def parse_jwks(document: object) -> dict[str, Any]:
    """Keep only RSA signature keys usable with RS256 (the encryption key is ignored)."""
    keys: dict[str, Any] = {}
    entries = document.get("keys") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        return keys
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        kid = entry.get("kid")
        if (
            not isinstance(kid, str)
            or entry.get("kty") != "RSA"
            or entry.get("use", "sig") != "sig"
            or entry.get("alg", "RS256") != "RS256"
        ):
            continue
        try:
            keys[kid] = RSAAlgorithm.from_jwk(json.dumps(entry))
        except (ValueError, KeyError, jwt.PyJWTError):
            logger.warning("ignoring a JWKS entry that cannot be parsed")
    return keys


class JwksCache:
    def __init__(
        self,
        url: str,
        client: httpx.AsyncClient,
        *,
        ttl_seconds: float,
        min_refresh_interval_seconds: float,
        timeout: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._url = url
        self._client = client
        self._ttl = ttl_seconds
        self._min_interval = min_refresh_interval_seconds
        self._timeout = timeout
        self._clock = clock
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0
        self._last_attempt: float | None = None
        self._lock = asyncio.Lock()

    async def get_key(self, kid: str) -> Any:
        now = self._clock()
        if self._keys and now - self._fetched_at < self._ttl and kid in self._keys:
            return self._keys[kid]

        async with self._lock:
            now = self._clock()
            fresh = bool(self._keys) and now - self._fetched_at < self._ttl
            need_refresh = not fresh or kid not in self._keys
            may_refresh = (
                self._last_attempt is None or now - self._last_attempt >= self._min_interval
            )
            if need_refresh:
                if may_refresh:
                    await self._refresh()
                elif not self._keys:
                    raise IdentityProviderUnavailableError("the signing keys are not available")
            key = self._keys.get(kid)
        if key is None:
            raise UnauthenticatedError("the token was signed with an unknown key")
        return key

    async def _refresh(self) -> None:
        self._last_attempt = self._clock()
        try:
            response = await self._client.get(self._url, timeout=self._timeout)
            response.raise_for_status()
            keys = parse_jwks(response.json())
            if not keys:
                raise ValueError("the key set contains no usable signing key")
        except (httpx.HTTPError, ValueError) as error:
            logger.warning("JWKS refresh failed (%s)", type(error).__name__)
            if not self._keys:
                raise IdentityProviderUnavailableError(
                    "the signing keys cannot be fetched"
                ) from error
            return  # keep serving the stale keys
        self._keys = keys
        self._fetched_at = self._last_attempt
