from __future__ import annotations

import json
from collections.abc import Callable
from uuid import UUID

import httpx
import pytest
from purgatory import AsyncCircuitBreakerFactory

from src.domain.errors import (
    EmailAlreadyRegisteredError,
    IdentityProviderUnavailableError,
    UserNotFoundError,
)
from src.domain.value_objects import Email, FullName, RoleName
from src.infrastructure.identity.keycloak_admin import (
    KeycloakAdminConfig,
    KeycloakAdminIdentityProvider,
)

USER_ID = UUID("00000000-0000-4000-8000-0000000000aa")
CONFIG = KeycloakAdminConfig(
    base_url="http://keycloak.test",
    realm="clinilink",
    client_id="user-auth-service-admin",
    client_secret="secret-value-must-not-leak",
)
USERS = f"/admin/realms/clinilink/users/{USER_ID}"
MAPPINGS = f"{USERS}/role-mappings/realm"


def user_body(*, enabled: bool = True) -> dict[str, object]:
    return {
        "id": str(USER_ID),
        "email": "Doc@Clinilink.test",
        "enabled": enabled,
        "emailVerified": True,
        "firstName": "Doc",
        "lastName": "Tor",
    }


class Server:
    """Scripted Keycloak: answers the token endpoint itself, everything else via `responder`."""

    def __init__(self, responder: Callable[[httpx.Request], httpx.Response]) -> None:
        self.responder = responder
        self.token_requests = 0
        self.api_requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/protocol/openid-connect/token"):
            self.token_requests += 1
            return httpx.Response(
                200, json={"access_token": f"token-{self.token_requests}", "expires_in": 300}
            )
        self.api_requests.append(request)
        return self.responder(request)

    def sequence(self) -> list[tuple[str, str]]:
        return [(r.method, r.url.path) for r in self.api_requests]


def make(
    responder: Callable[[httpx.Request], httpx.Response], *, threshold: int = 5
) -> tuple[KeycloakAdminIdentityProvider, Server]:
    server = Server(responder)
    client = httpx.AsyncClient(transport=httpx.MockTransport(server.handle))
    provider = KeycloakAdminIdentityProvider(
        CONFIG,
        client,
        breakers=AsyncCircuitBreakerFactory(default_threshold=threshold, default_ttl=60.0),
        retry_wait=(0.0, 0.0),
    )
    return provider, server


def ok_user(_: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=user_body())


#  tokens and auth


async def test_token_is_requested_once_and_reused() -> None:
    provider, server = make(ok_user)
    await provider.get_user(USER_ID)
    await provider.get_user(USER_ID)
    assert server.token_requests == 1
    assert {r.headers["Authorization"] for r in server.api_requests} == {"Bearer token-1"}


async def test_a_401_refreshes_the_token_once_and_retries() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] == "Bearer token-1":
            return httpx.Response(401)
        return httpx.Response(200, json=user_body())

    provider, server = make(responder)
    user = await provider.get_user(USER_ID)
    assert user is not None
    assert server.token_requests == 2


async def test_credentials_that_stay_rejected_are_reported_as_unavailable() -> None:
    provider, _ = make(lambda _: httpx.Response(401))
    with pytest.raises(IdentityProviderUnavailableError):
        await provider.get_user(USER_ID)


async def test_secret_is_not_in_the_config_repr() -> None:
    assert "secret-value-must-not-leak" not in repr(CONFIG)


# ---------- retry


async def test_one_503_is_retried_then_succeeds() -> None:
    answers = [httpx.Response(503), httpx.Response(200, json=user_body())]
    provider, server = make(lambda _: answers.pop(0))
    assert await provider.get_user(USER_ID) is not None
    assert len(server.api_requests) == 2


async def test_two_503s_become_identity_provider_unavailable() -> None:
    provider, server = make(lambda _: httpx.Response(503))
    with pytest.raises(IdentityProviderUnavailableError):
        await provider.get_user(USER_ID)
    assert len(server.api_requests) == 2


async def test_create_user_is_not_retried_after_a_read_timeout() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    provider, server = make(responder)
    with pytest.raises(IdentityProviderUnavailableError):
        await provider.create_user(email=Email("a@b.fr"), full_name=FullName("A", "B"))
    assert len(server.api_requests) == 1


async def test_create_user_is_retried_when_the_request_was_never_sent() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    provider, server = make(responder)
    with pytest.raises(IdentityProviderUnavailableError):
        await provider.create_user(email=Email("a@b.fr"), full_name=FullName("A", "B"))
    assert len(server.api_requests) == 2


async def test_reads_are_retried_after_a_read_timeout() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    provider, server = make(responder)
    with pytest.raises(IdentityProviderUnavailableError):
        await provider.get_user(USER_ID)
    assert len(server.api_requests) == 2


#  circuit breaker


async def test_circuit_opens_after_repeated_failures_and_then_fails_fast() -> None:
    provider, server = make(lambda _: httpx.Response(503), threshold=2)
    for _ in range(2):
        with pytest.raises(IdentityProviderUnavailableError):
            await provider.get_user(USER_ID)
    sent_before = len(server.api_requests)

    with pytest.raises(IdentityProviderUnavailableError, match="circuit"):
        await provider.get_user(USER_ID)
    assert len(server.api_requests) == sent_before


async def test_client_errors_never_open_the_circuit() -> None:
    provider, _ = make(lambda _: httpx.Response(404), threshold=2)
    for _ in range(6):
        assert await provider.get_user(USER_ID) is None


async def test_a_failed_setup_email_does_not_open_the_circuit() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/execute-actions-email"):
            return httpx.Response(500)
        return httpx.Response(200, json=user_body())

    provider, _ = make(responder, threshold=1)
    with pytest.raises(IdentityProviderUnavailableError, match="email"):
        await provider.send_account_setup_email(USER_ID)
    assert await provider.get_user(USER_ID) is not None


# ----------------------------------------------------------------- request contracts


async def test_create_user_payload_and_id_from_location() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            201,
            headers={"Location": f"http://keycloak.test/admin/realms/clinilink/users/{USER_ID}"},
        )

    provider, server = make(responder)
    created = await provider.create_user(
        email=Email("New.Doctor@Clinilink.test"), full_name=FullName("New", "Doctor")
    )
    assert created == USER_ID
    request = server.api_requests[0]
    assert (request.method, request.url.path) == ("POST", "/admin/realms/clinilink/users")
    assert json.loads(request.content) == {
        "username": "new.doctor@clinilink.test",
        "email": "new.doctor@clinilink.test",
        "firstName": "New",
        "lastName": "Doctor",
        "enabled": False,
        "emailVerified": False,
    }


async def test_create_user_conflict_means_email_already_registered() -> None:
    provider, _ = make(lambda _: httpx.Response(409))
    with pytest.raises(EmailAlreadyRegisteredError):
        await provider.create_user(email=Email("a@b.fr"), full_name=FullName("A", "B"))


async def test_find_user_by_email_uses_exact_search() -> None:
    provider, server = make(lambda _: httpx.Response(200, json=[user_body()]))
    found = await provider.find_user_by_email(Email("doc@clinilink.test"))
    assert found is not None
    assert found.user_id == USER_ID
    assert dict(server.api_requests[0].url.params) == {
        "email": "doc@clinilink.test",
        "exact": "true",
    }


def role_server(current: list[dict[str, str]]) -> Callable[[httpx.Request], httpx.Response]:
    def responder(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path.endswith("/roles/DOCTOR"):
            return httpx.Response(200, json={"id": "role-doctor", "name": "DOCTOR"})
        if request.method == "GET" and path == MAPPINGS:
            return httpx.Response(200, json=current)
        return httpx.Response(204)

    return responder


async def test_set_single_role_adds_the_role_then_removes_the_default_role() -> None:
    default = {"id": "d1", "name": "default-roles-clinilink"}
    provider, server = make(role_server([default]))

    await provider.set_single_role(USER_ID, RoleName.DOCTOR)

    assert server.sequence() == [
        ("GET", "/admin/realms/clinilink/roles/DOCTOR"),
        ("GET", MAPPINGS),
        ("POST", MAPPINGS),
        ("DELETE", MAPPINGS),
    ]
    assert json.loads(server.api_requests[2].content) == [{"id": "role-doctor", "name": "DOCTOR"}]
    assert json.loads(server.api_requests[3].content) == [default]


async def test_set_single_role_is_a_noop_when_already_correct() -> None:
    provider, server = make(role_server([{"id": "role-doctor", "name": "DOCTOR"}]))
    await provider.set_single_role(USER_ID, RoleName.DOCTOR)
    assert [method for method, _ in server.sequence()] == ["GET", "GET"]


async def test_set_single_role_for_an_unknown_role_is_unavailable() -> None:
    provider, _ = make(lambda _: httpx.Response(404))
    with pytest.raises(IdentityProviderUnavailableError, match="not provisioned"):
        await provider.set_single_role(USER_ID, RoleName.DOCTOR)


async def test_set_enabled_puts_the_whole_user_and_skips_when_unchanged() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=user_body(enabled=False))
        return httpx.Response(204)

    provider, server = make(responder)
    await provider.set_enabled(USER_ID, True)
    put = server.api_requests[-1]
    assert (put.method, put.url.path) == ("PUT", USERS)
    assert json.loads(put.content) == {**user_body(enabled=False), "enabled": True}

    await provider.set_enabled(USER_ID, False)
    assert [method for method, _ in server.sequence()] == ["GET", "PUT", "GET"]


async def test_set_enabled_for_an_unknown_user() -> None:
    provider, _ = make(lambda _: httpx.Response(404))
    with pytest.raises(UserNotFoundError):
        await provider.set_enabled(USER_ID, True)


async def test_set_name_puts_the_whole_user_and_skips_when_unchanged() -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=user_body())
        return httpx.Response(204)

    provider, server = make(responder)
    await provider.set_name(USER_ID, FullName("Bahij", "Ghazal"))
    put = server.api_requests[-1]
    assert (put.method, put.url.path) == ("PUT", USERS)
    assert json.loads(put.content) == {**user_body(), "firstName": "Bahij", "lastName": "Ghazal"}

    await provider.set_name(USER_ID, FullName("Doc", "Tor"))
    assert [method for method, _ in server.sequence()] == ["GET", "PUT", "GET"]


async def test_set_name_for_an_unknown_user() -> None:
    provider, _ = make(lambda _: httpx.Response(404))
    with pytest.raises(UserNotFoundError):
        await provider.set_name(USER_ID, FullName("A", "B"))


async def test_get_user_reads_the_name() -> None:
    provider, _ = make(ok_user)
    user = await provider.get_user(USER_ID)
    assert user is not None
    assert (user.first_name, user.last_name) == ("Doc", "Tor")


async def test_get_roles_keeps_only_clinilink_roles() -> None:
    names = ["offline_access", "DOCTOR", "default-roles-clinilink", "uma_authorization"]
    provider, _ = make(lambda _: httpx.Response(200, json=[{"name": name} for name in names]))
    assert await provider.get_roles(USER_ID) == frozenset({RoleName.DOCTOR})


async def test_logout_posts_to_the_logout_endpoint() -> None:
    provider, server = make(lambda _: httpx.Response(204))
    await provider.logout_all_sessions(USER_ID)
    assert server.sequence() == [("POST", f"{USERS}/logout")]


async def test_delete_treats_a_missing_user_as_deleted() -> None:
    provider, _ = make(lambda _: httpx.Response(404))
    await provider.delete_user(USER_ID)


async def test_setup_email_request_shape() -> None:
    provider, server = make(lambda _: httpx.Response(204))
    await provider.send_account_setup_email(USER_ID)
    request = server.api_requests[0]
    assert (request.method, request.url.path) == ("PUT", f"{USERS}/execute-actions-email")
    assert dict(request.url.params) == {
        "client_id": "clinilink-web",
        "redirect_uri": "http://localhost:5173/",
        "lifespan": "86400",
    }
    assert json.loads(request.content) == ["VERIFY_EMAIL", "UPDATE_PASSWORD"]
