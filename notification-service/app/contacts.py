"""Names and email addresses from user-auth-service.

Events carry identifiers only. For each recipient this service asks user-auth-service
(GET /internal/v1/users/{id}/contact), authenticated with its own Keycloak service account
(client-credentials grant). Answers are cached for a few minutes; no permanent copy is kept.
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import Settings

log = logging.getLogger(__name__)


class ContactUnavailable(Exception):
    """user-auth-service or Keycloak cannot answer now: the event is retried later."""


@dataclass(frozen=True)
class Contact:
    user_id: uuid.UUID
    email: str | None  # None unless the account is active
    first_name: str | None
    last_name: str | None


class ContactDirectory(Protocol):
    async def get(self, user_id: uuid.UUID) -> Contact | None:
        """None when user-auth-service has no such account. Raises ContactUnavailable."""
        ...


class UserAuthContacts:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None):
        self.s = settings
        self._http = client or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
        self._token: str | None = None
        self._token_expires = 0.0
        self._token_lock = asyncio.Lock()
        self._cache: dict[uuid.UUID, tuple[float, Contact | None]] = {}

    async def get(self, user_id: uuid.UUID) -> Contact | None:
        cached = self._cache.get(user_id)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        contact = await self._fetch(user_id)
        self._cache[user_id] = (time.monotonic() + self.s.contact_cache_seconds, contact)
        return contact

    async def _fetch(self, user_id: uuid.UUID, retried: bool = False) -> Contact | None:
        url = f"{self.s.user_auth_url}/internal/v1/users/{user_id}/contact"
        try:
            r = await self._http.get(url, headers={"Authorization": f"Bearer {await self._service_token()}"})
        except httpx.HTTPError as e:
            raise ContactUnavailable(f"user-auth-service unreachable: {e}") from e
        if r.status_code == 401 and not retried:  # token revoked or expired early: get a new one
            self._token = None
            return await self._fetch(user_id, retried=True)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise ContactUnavailable(f"user-auth-service answered {r.status_code}")
        body = r.json()
        return Contact(user_id=user_id, email=body.get("email"),
                       first_name=body.get("first_name"), last_name=body.get("last_name"))

    async def _service_token(self) -> str:
        async with self._token_lock:
            if self._token and self._token_expires > time.monotonic():
                return self._token
            if self.s.keycloak_client_secret is None:
                raise ContactUnavailable("NOTIFICATION_KC_CLIENT_SECRET is not set")
            try:
                r = await self._http.post(self.s.keycloak_token_url, data={
                    "grant_type": "client_credentials",
                    "client_id": self.s.keycloak_client_id,
                    "client_secret": self.s.keycloak_client_secret.get_secret_value(),
                })
            except httpx.HTTPError as e:
                raise ContactUnavailable(f"Keycloak unreachable: {e}") from e
            if r.status_code != 200:
                raise ContactUnavailable(f"Keycloak refused the service account ({r.status_code})")
            body = r.json()
            self._token = body["access_token"]
            # Renew 30 s before it expires.
            self._token_expires = time.monotonic() + max(int(body.get("expires_in", 60)) - 30, 5)
            return self._token

    async def close(self) -> None:
        await self._http.aclose()
