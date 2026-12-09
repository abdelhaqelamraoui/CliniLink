"""Keycloak Admin REST adapter for the IdentityProvider port.

Resilience: explicit timeouts, ONE jittered retry (tenacity) for transient failures, a circuit
breaker (purgatory) around the whole call. Secrets are never logged.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import httpx
from purgatory import AsyncCircuitBreakerFactory
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_random

from src.application.identity import IdentityUser
from src.domain.errors import (
    EmailAlreadyRegisteredError,
    IdentityProviderUnavailableError,
    InvalidValueError,
    UserNotFoundError,
)
from src.domain.value_objects import Email, FullName, RoleName

logger = logging.getLogger(__name__)

_BREAKER_NAME = "keycloak-admin"
_TOKEN_SKEW_SECONDS = 30.0
_CLINILINK_ROLES = {role.value for role in RoleName}
_SETUP_ACTIONS = ["VERIFY_EMAIL", "UPDATE_PASSWORD"]


@dataclass(frozen=True, slots=True)
class KeycloakAdminConfig:
    base_url: str  # container-to-container URL, e.g. http://keycloak:8080
    realm: str
    client_id: str
    client_secret: str = field(repr=False)
    connect_timeout: float = 2.0
    read_timeout: float = 5.0
    email_timeout: float = 20.0
    setup_email_client_id: str = "clinilink-web"
    setup_email_redirect_uri: str = "http://localhost:5173/"
    setup_email_lifespan_seconds: int = 86400


class _Transient(Exception):
    """A failure worth one retry. ``not_processed`` = the server cannot have acted on it."""

    def __init__(self, reason: str, *, not_processed: bool) -> None:
        super().__init__(reason)
        self.not_processed = not_processed


class KeycloakAdminIdentityProvider:
    def __init__(
        self,
        config: KeycloakAdminConfig,
        client: httpx.AsyncClient,
        *,
        breakers: AsyncCircuitBreakerFactory | None = None,
        retry_wait: tuple[float, float] = (0.1, 0.3),
    ) -> None:
        self._config = config
        self._client = client
        self._breakers = breakers or AsyncCircuitBreakerFactory(
            default_threshold=5, default_ttl=30.0
        )
        self._retry_wait = retry_wait
        self._admin = f"{config.base_url}/admin/realms/{config.realm}"
        self._token_url = f"{config.base_url}/realms/{config.realm}/protocol/openid-connect/token"
        self._timeout = httpx.Timeout(
            connect=config.connect_timeout,
            read=config.read_timeout,
            write=config.read_timeout,
            pool=config.connect_timeout,
        )
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._token_lock = asyncio.Lock()

    # port methods

    async def create_user(self, *, email: Email, full_name: FullName) -> UUID:
        response = await self._call(
            "POST",
            "/users",
            json={
                "username": email.value,
                "email": email.value,
                "firstName": full_name.first_name,
                "lastName": full_name.last_name,
                "enabled": False,
                "emailVerified": False,
            },
            idempotent=False,
        )
        if response.status_code == 201:
            location = response.headers.get("Location", "").rstrip("/")
            try:
                return UUID(location.rsplit("/", 1)[-1])
            except ValueError as error:
                raise self._unexpected(response, "read the id of the created user") from error
        if response.status_code == 409:
            raise EmailAlreadyRegisteredError("an identity with this email already exists")
        if response.status_code == 400:
            raise InvalidValueError("identity", "the identity provider rejected the user data")
        raise self._unexpected(response, "create a user")

    async def find_user_by_email(self, email: Email) -> IdentityUser | None:
        response = await self._call("GET", "/users", params={"email": email.value, "exact": "true"})
        if response.status_code != 200:
            raise self._unexpected(response, "search users")
        for item in response.json():
            if str(item.get("email", "")).lower() == email.value:
                return self._to_user(item)
        return None

    async def get_user(self, user_id: UUID) -> IdentityUser | None:
        response = await self._call("GET", f"/users/{user_id}")
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise self._unexpected(response, "read a user")
        return self._to_user(response.json())

    async def get_roles(self, user_id: UUID) -> frozenset[RoleName]:
        response = await self._call("GET", f"/users/{user_id}/role-mappings/realm/composite")
        self._require_user(response, "read user roles")
        return frozenset(
            RoleName(item["name"])
            for item in response.json()
            if item.get("name") in _CLINILINK_ROLES
        )

    async def set_single_role(self, user_id: UUID, role: RoleName) -> None:
        role_response = await self._call("GET", f"/roles/{role.value}")
        if role_response.status_code == 404:
            raise IdentityProviderUnavailableError(
                "the role is not provisioned in the identity provider"
            )
        if role_response.status_code != 200:
            raise self._unexpected(role_response, "read a realm role")
        role_representation = role_response.json()

        mappings = await self._call("GET", f"/users/{user_id}/role-mappings/realm")
        self._require_user(mappings, "read user role mappings")
        current: list[dict[str, Any]] = mappings.json()

        if not any(item.get("name") == role.value for item in current):
            added = await self._call(
                "POST", f"/users/{user_id}/role-mappings/realm", json=[role_representation]
            )
            self._require_no_content(added, "map a realm role")
        stale = [item for item in current if item.get("name") != role.value]
        if stale:
            removed = await self._call(
                "DELETE", f"/users/{user_id}/role-mappings/realm", json=stale
            )
            self._require_no_content(removed, "remove realm role mappings")

    async def set_enabled(self, user_id: UUID, enabled: bool) -> None:
        await self._update_user(user_id, {"enabled": enabled})

    async def set_name(self, user_id: UUID, full_name: FullName) -> None:
        await self._update_user(
            user_id, {"firstName": full_name.first_name, "lastName": full_name.last_name}
        )

    async def _update_user(self, user_id: UUID, changes: dict[str, Any]) -> None:
        """Read the user, then PUT it back with ``changes`` (skipped when nothing differs).

        Keycloak's PUT replaces the representation, so the whole user is sent back.
        """
        response = await self._call("GET", f"/users/{user_id}")
        self._require_user(response, "read a user")
        representation: dict[str, Any] = response.json()
        if all(representation.get(key) == value for key, value in changes.items()):
            return
        representation.update(changes)
        updated = await self._call("PUT", f"/users/{user_id}", json=representation)
        if updated.status_code == 400:
            raise InvalidValueError("identity", "the identity provider rejected the user update")
        self._require_user(updated, "update a user")

    async def logout_all_sessions(self, user_id: UUID) -> None:
        response = await self._call("POST", f"/users/{user_id}/logout")
        self._require_user(response, "log out user sessions")

    async def send_account_setup_email(self, user_id: UUID) -> None:
        response = await self._call(
            "PUT",
            f"/users/{user_id}/execute-actions-email",
            params={
                "client_id": self._config.setup_email_client_id,
                "redirect_uri": self._config.setup_email_redirect_uri,
                "lifespan": str(self._config.setup_email_lifespan_seconds),
            },
            json=_SETUP_ACTIONS,
            idempotent=False,
            request_timeout=httpx.Timeout(
                self._config.email_timeout, connect=self._config.connect_timeout
            ),
            tolerate_server_error=True,
        )
        if response.status_code == 404:
            raise UserNotFoundError("the identity does not exist")
        if response.status_code != 204:
            logger.warning("setup e-mail request answered HTTP %s", response.status_code)
            raise IdentityProviderUnavailableError("the account setup email could not be sent")

    async def delete_user(self, user_id: UUID) -> None:
        response = await self._call("DELETE", f"/users/{user_id}")
        if response.status_code not in (204, 404):
            raise self._unexpected(response, "delete a user")

    # HTTP plumbing

    async def _call(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, str] | None = None,
        idempotent: bool = True,
        request_timeout: httpx.Timeout | None = None,
        tolerate_server_error: bool = False,
    ) -> httpx.Response:
        try:
            breaker = await self._breakers.get_breaker(_BREAKER_NAME)
            async with breaker:
                return await self._with_retry(
                    method, path, json, params, idempotent, request_timeout, tolerate_server_error
                )
        except IdentityProviderUnavailableError:
            raise
        except Exception as error:
            if type(error).__module__.startswith("purgatory"):
                raise IdentityProviderUnavailableError(
                    "the identity provider is temporarily unavailable (circuit open)"
                ) from error
            raise

    async def _with_retry(
        self,
        method: str,
        path: str,
        json: Any,
        params: dict[str, str] | None,
        idempotent: bool,
        request_timeout: httpx.Timeout | None,
        tolerate_server_error: bool,
    ) -> httpx.Response:
        def worth_retrying(error: BaseException) -> bool:
            return isinstance(error, _Transient) and (idempotent or error.not_processed)

        retrying = AsyncRetrying(
            stop=stop_after_attempt(2),
            wait=wait_random(min=self._retry_wait[0], max=self._retry_wait[1]),
            retry=retry_if_exception(worth_retrying),
            reraise=True,
        )
        try:
            async for attempt in retrying:
                with attempt:
                    return await self._attempt(
                        method, path, json, params, request_timeout, tolerate_server_error
                    )
        except _Transient as error:
            raise IdentityProviderUnavailableError(
                "the identity provider is temporarily unavailable"
            ) from error
        raise AssertionError("unreachable")

    async def _attempt(
        self,
        method: str,
        path: str,
        json: Any,
        params: dict[str, str] | None,
        request_timeout: httpx.Timeout | None,
        tolerate_server_error: bool,
    ) -> httpx.Response:
        response = await self._send(method, path, json, params, request_timeout, force_token=False)
        if response.status_code == 401:
            response = await self._send(
                method, path, json, params, request_timeout, force_token=True
            )
        if response.status_code == 401:
            raise IdentityProviderUnavailableError(
                "the identity provider rejected the adapter credentials"
            )
        if response.status_code in (502, 503):
            raise _Transient(f"HTTP {response.status_code}", not_processed=True)
        if response.status_code == 504:
            raise _Transient("HTTP 504", not_processed=False)
        if response.status_code >= 500 and not tolerate_server_error:
            raise IdentityProviderUnavailableError(
                "the identity provider failed to process the request"
            )
        return response

    async def _send(
        self,
        method: str,
        path: str,
        json: Any,
        params: dict[str, str] | None,
        request_timeout: httpx.Timeout | None,
        *,
        force_token: bool,
    ) -> httpx.Response:
        token = await self._access_token(force=force_token)
        try:
            return await self._client.request(
                method,
                f"{self._admin}{path}",
                json=json,
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                timeout=request_timeout or self._timeout,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise _Transient("connection failed", not_processed=True) from error
        except httpx.TransportError as error:
            raise _Transient("transport error", not_processed=False) from error

    async def _access_token(self, *, force: bool) -> str:
        async with self._token_lock:
            if not force and self._token and time.monotonic() < self._token_expires_at:
                return self._token
            try:
                response = await self._client.post(
                    self._token_url,
                    data={
                        "grant_type": "client_credentials",
                        "client_id": self._config.client_id,
                        "client_secret": self._config.client_secret,
                    },
                    timeout=self._timeout,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout) as error:
                raise _Transient("token endpoint unreachable", not_processed=True) from error
            except httpx.TransportError as error:
                raise _Transient("token endpoint transport error", not_processed=False) from error
            if response.status_code in (502, 503, 504):
                raise _Transient(f"token endpoint HTTP {response.status_code}", not_processed=True)
            if response.status_code != 200:
                logger.error(
                    "token request for the admin client answered HTTP %s", response.status_code
                )
                raise IdentityProviderUnavailableError(
                    "authentication to the identity provider failed"
                )
            body = response.json()
            self._token = str(body["access_token"])
            self._token_expires_at = (
                time.monotonic() + float(body.get("expires_in", 60)) - _TOKEN_SKEW_SECONDS
            )
            return self._token

    # helpers

    @staticmethod
    def _to_user(body: dict[str, Any]) -> IdentityUser:
        return IdentityUser(
            user_id=UUID(str(body["id"])),
            email=str(body.get("email", "")).lower(),
            enabled=bool(body.get("enabled", False)),
            email_verified=bool(body.get("emailVerified", False)),
            first_name=str(body.get("firstName") or ""),
            last_name=str(body.get("lastName") or ""),
        )

    def _require_user(self, response: httpx.Response, action: str) -> None:
        if response.status_code == 404:
            raise UserNotFoundError("the identity does not exist")
        if response.status_code not in (200, 204):
            raise self._unexpected(response, action)

    def _require_no_content(self, response: httpx.Response, action: str) -> None:
        if response.status_code == 404:
            raise UserNotFoundError("the identity does not exist")
        if response.status_code != 204:
            raise self._unexpected(response, action)

    @staticmethod
    def _unexpected(response: httpx.Response, action: str) -> IdentityProviderUnavailableError:
        logger.warning(
            "identity provider answered HTTP %s while trying to %s", response.status_code, action
        )
        return IdentityProviderUnavailableError(
            f"unexpected response from the identity provider while trying to {action}"
        )
