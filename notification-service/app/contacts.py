"""Names and email addresses from user-auth-service.

Events carry identifiers only, so this service asks user-auth-service
(GET /internal/v1/users/{id}/contact) with its own Keycloak service account
(client-credentials grant). No copy is kept.
"""

import asyncio
import time
import uuid
from dataclasses import dataclass

import httpx

from app.config import Settings


class ContactUnavailable(Exception):
    """user-auth-service or Keycloak cannot answer now: try again later."""


@dataclass(frozen=True)
class Contact:
    user_id: uuid.UUID
    email: str | None  # None unless the account is active
    first_name: str | None
    last_name: str | None


class UserAuthContacts:
    def __init__(self, settings: Settings):
        self.s = settings
        self._http = httpx.AsyncClient(timeout=3.0)
        self._token: str | None = None
        self._token_expires = 0.0
        self._token_lock = asyncio.Lock()

    async def get(self, user_id: uuid.UUID, retried: bool = False) -> Contact | None:
        """None when user-auth-service has no such account. Raises ContactUnavailable."""
        url = f"{self.s.user_auth_url}/internal/v1/users/{user_id}/contact"
        try:
            r = await self._http.get(url, headers={"Authorization": f"Bearer {await self._service_token()}"})
        except httpx.HTTPError as e:
            raise ContactUnavailable(f"user-auth-service unreachable: {e}") from e
        if r.status_code == 401 and not retried:  # token expired early: get a new one
            self._token = None
            return await self.get(user_id, retried=True)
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
            if not self.s.keycloak_client_secret:
                raise ContactUnavailable("NOTIFICATION_KC_CLIENT_SECRET is not set")
            try:
                r = await self._http.post(self.s.keycloak_token_url, data={
                    "grant_type": "client_credentials",
                    "client_id": self.s.keycloak_client_id,
                    "client_secret": self.s.keycloak_client_secret,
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
