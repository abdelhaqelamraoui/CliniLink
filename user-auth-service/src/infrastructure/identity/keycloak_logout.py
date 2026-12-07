"""Ends a Keycloak session from a refresh token (public-client back-channel logout)."""

from __future__ import annotations

import asyncio
import logging

import httpx

from src.domain.errors import IdentityProviderUnavailableError

logger = logging.getLogger(__name__)

_ATTEMPTS = 2


class KeycloakSessionRevoker:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        base_url: str,  # container-reachable, e.g. http://keycloak:8080
        realm: str,
        timeout: float = 5.0,
        retry_wait_seconds: float = 0.2,
    ) -> None:
        self._client = client
        self._url = f"{base_url.rstrip('/')}/realms/{realm}/protocol/openid-connect/logout"
        self._timeout = timeout
        self._retry_wait = retry_wait_seconds

    async def revoke(self, *, client_id: str, refresh_token: str) -> None:
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                response = await self._client.post(
                    self._url,
                    data={"client_id": client_id, "refresh_token": refresh_token},
                    timeout=self._timeout,
                )
            except httpx.TransportError as error:
                if attempt < _ATTEMPTS:
                    await asyncio.sleep(self._retry_wait)
                    continue
                raise IdentityProviderUnavailableError(
                    "the identity provider is temporarily unavailable"
                ) from error

            status = response.status_code
            if status in (200, 204):
                return
            if status == 400:
                # The token is invalid, expired or its session no longer exists: already logged out.
                logger.info("logout: the session was already ended (HTTP 400)")
                return
            if status in (502, 503, 504) and attempt < _ATTEMPTS:
                await asyncio.sleep(self._retry_wait)
                continue
            logger.warning("logout: unexpected identity provider answer HTTP %s", status)
            raise IdentityProviderUnavailableError(
                "the identity provider could not end the session"
            )
