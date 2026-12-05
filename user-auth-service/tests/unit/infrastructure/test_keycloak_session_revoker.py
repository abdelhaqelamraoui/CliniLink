from __future__ import annotations

from collections.abc import Callable
from urllib.parse import parse_qs

import httpx
import pytest

from src.domain.errors import IdentityProviderUnavailableError
from src.infrastructure.identity.keycloak_logout import KeycloakSessionRevoker

URL_PATH = "/realms/clinilink/protocol/openid-connect/logout"
SECRET_TOKEN = "refresh-token-value-that-must-not-leak"


def make(
    responder: Callable[[httpx.Request], httpx.Response],
) -> tuple[KeycloakSessionRevoker, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return responder(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    revoker = KeycloakSessionRevoker(
        client, base_url="http://keycloak.test", realm="clinilink", retry_wait_seconds=0.0
    )
    return revoker, seen


async def test_it_posts_the_client_and_the_refresh_token_as_a_form() -> None:
    revoker, seen = make(lambda _: httpx.Response(204))

    await revoker.revoke(client_id="clinilink-web", refresh_token=SECRET_TOKEN)

    (request,) = seen
    assert (request.method, request.url.path) == ("POST", URL_PATH)
    assert parse_qs(request.content.decode()) == {
        "client_id": ["clinilink-web"],
        "refresh_token": [SECRET_TOKEN],
    }
    assert "authorization" not in request.headers


@pytest.mark.parametrize("status", [200, 204, 400])
async def test_success_and_an_already_ended_session_are_ok(status: int) -> None:
    revoker, _ = make(lambda _: httpx.Response(status))
    await revoker.revoke(client_id="clinilink-web", refresh_token=SECRET_TOKEN)


async def test_one_transient_failure_is_retried() -> None:
    answers = [httpx.Response(503), httpx.Response(204)]
    revoker, seen = make(lambda _: answers.pop(0))
    await revoker.revoke(client_id="clinilink-web", refresh_token=SECRET_TOKEN)
    assert len(seen) == 2


async def test_a_persistent_outage_is_reported_without_leaking_the_token() -> None:
    revoker, seen = make(lambda _: httpx.Response(503))
    with pytest.raises(IdentityProviderUnavailableError) as error:
        await revoker.revoke(client_id="clinilink-web", refresh_token=SECRET_TOKEN)
    assert len(seen) == 2
    assert SECRET_TOKEN not in str(error.value)


@pytest.mark.parametrize("status", [401, 403, 500])
async def test_other_answers_are_failures_without_retry(status: int) -> None:
    revoker, seen = make(lambda _: httpx.Response(status))
    with pytest.raises(IdentityProviderUnavailableError):
        await revoker.revoke(client_id="clinilink-web", refresh_token=SECRET_TOKEN)
    assert len(seen) == 1


async def test_connection_errors_are_retried_then_reported() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    revoker, seen = make(refuse)
    with pytest.raises(IdentityProviderUnavailableError):
        await revoker.revoke(client_id="clinilink-web", refresh_token=SECRET_TOKEN)
    assert len(seen) == 2
