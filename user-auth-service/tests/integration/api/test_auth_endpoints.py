from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest

from src.domain.errors import IdentityProviderUnavailableError
from tests.fakes.auth import FakeTokenValidator, principal
from tests.fakes.identity import FakeIdentityProvider
from tests.fakes.session import FakeSessionRevoker, make_refresh_token

pytestmark = pytest.mark.integration

LOGIN = "/api/v1/auth/login"
REGISTER = "/api/v1/auth/register"
LOGOUT = "/api/v1/auth/logout"
KEYCLOAK = "http://localhost:8080/realms/clinilink/protocol/openid-connect"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
USER = UUID("a0000000-0000-4000-8000-000000000001")


def query(**overrides: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "redirect_uri": "http://localhost:5173/callback",
        "state": "state-1234567890",
        "code_challenge": CHALLENGE,
        **overrides,
    }
    return {key: value for key, value in values.items() if value is not None}


def parameters(location: str) -> dict[str, str]:
    return {key: value[0] for key, value in parse_qs(urlsplit(location).query).items()}


# ====================================================================== login / register


async def test_login_redirects_to_keycloak_without_a_token(client: httpx.AsyncClient) -> None:
    response = await client.get(LOGIN, params=query(nonce="nonce-1234567890", ui_locales="fr"))

    location = response.headers["location"]
    assert response.status_code == 302
    assert location.startswith(f"{KEYCLOAK}/auth?")
    assert parameters(location) == {
        "response_type": "code",
        "client_id": "clinilink-web",
        "redirect_uri": "http://localhost:5173/callback",
        "scope": "openid profile email",
        "state": "state-1234567890",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "nonce": "nonce-1234567890",
        "ui_locales": "fr",
    }
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers


async def test_login_passes_the_arabic_locale_to_keycloak(client: httpx.AsyncClient) -> None:
    response = await client.get(LOGIN, params=query(ui_locales="ar"))

    assert response.status_code == 302
    assert parameters(response.headers["location"])["ui_locales"] == "ar"


async def test_register_redirects_to_the_registration_page(client: httpx.AsyncClient) -> None:
    response = await client.get(REGISTER, params=query())
    assert response.status_code == 302
    assert response.headers["location"].startswith(f"{KEYCLOAK}/registrations?")
    assert parameters(response.headers["location"])["code_challenge_method"] == "S256"


@pytest.mark.parametrize("path", [LOGIN, REGISTER])
async def test_json_mode_returns_the_same_url(client: httpx.AsyncClient, path: str) -> None:
    redirect = await client.get(path, params=query())
    as_json = await client.get(path, params=query(format="json"))

    assert as_json.status_code == 200
    assert as_json.json() == {"authorization_url": redirect.headers["location"]}
    assert as_json.headers["cache-control"] == "no-store"


async def test_a_custom_scope_and_the_correlation_id(client: httpx.AsyncClient) -> None:
    response = await client.get(
        LOGIN, params=query(scope="openid email"), headers={"X-Correlation-ID": "trace-login"}
    )
    assert parameters(response.headers["location"])["scope"] == "openid email"
    assert response.headers["x-correlation-id"] == "trace-login"


@pytest.mark.parametrize("path", [LOGIN, REGISTER])
@pytest.mark.parametrize(
    "overrides",
    [
        {"redirect_uri": None},
        {"state": None},
        {"code_challenge": None},
        {"state": "short"},
        {"state": "has spaces in it"},
        {"code_challenge": "too-short"},
        {"code_challenge": "!" * 43},
        {"code_challenge_method": "plain"},
        {"nonce": "x"},
        {"ui_locales": "es"},
        {"format": "xml"},
        {"scope": "openid offline_access"},
        {"scope": "profile"},
        {"redirect_uri": "http://evil.example/callback"},
        {"redirect_uri": "http://localhost:5173.evil.com/callback"},
        {"redirect_uri": "javascript:alert(1)"},
        {"redirect_uri": "http://user@localhost:5173/callback"},
        {"redirect_uri": "http://localhost:5173/callback#x"},
    ],
)
async def test_invalid_requests_are_400_problems(
    client: httpx.AsyncClient, path: str, overrides: dict[str, Any]
) -> None:
    response = await client.get(path, params=query(**overrides))
    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "VALIDATION_FAILED"
    assert "location" not in response.headers


# ========================================================================== logout


def known_user(
    validator: FakeTokenValidator, token: str = "tok-user", user_id: UUID = USER
) -> dict[str, str]:
    validator.add(token, principal(user_id))
    return {"Authorization": f"Bearer {token}"}


async def test_logout_requires_an_access_token(client: httpx.AsyncClient) -> None:
    response = await client.post(LOGOUT, json={"all_sessions": True})
    assert (response.status_code, response.json()["code"]) == (401, "UNAUTHENTICATED")


async def test_logout_ends_the_session_of_the_refresh_token(
    client: httpx.AsyncClient, validator: FakeTokenValidator, revoker: FakeSessionRevoker
) -> None:
    refresh = make_refresh_token(USER)

    response = await client.post(
        LOGOUT, headers=known_user(validator), json={"refresh_token": refresh}
    )

    assert response.status_code == 204
    assert response.content == b""
    assert revoker.calls == [("clinilink-web", refresh)]


async def test_logout_works_without_an_ms1_profile(
    client: httpx.AsyncClient, validator: FakeTokenValidator, revoker: FakeSessionRevoker
) -> None:
    stranger = uuid4()  # authenticated in Keycloak, never provisioned in MS1
    response = await client.post(
        LOGOUT,
        headers=known_user(validator, "tok-stranger", stranger),
        json={"refresh_token": make_refresh_token(stranger)},
    )
    assert response.status_code == 204
    assert len(revoker.calls) == 1


async def test_logout_of_all_sessions_uses_keycloak_admin(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    identity: FakeIdentityProvider,
    revoker: FakeSessionRevoker,
) -> None:
    identity.add_user(USER, "user@clinilink.test")
    identity.users[USER].sessions = 2

    response = await client.post(LOGOUT, headers=known_user(validator), json={"all_sessions": True})

    assert response.status_code == 204
    assert identity.users[USER].sessions == 0
    assert revoker.calls == []


async def test_a_refresh_token_of_somebody_else_is_403(
    client: httpx.AsyncClient, validator: FakeTokenValidator, revoker: FakeSessionRevoker
) -> None:
    response = await client.post(
        LOGOUT, headers=known_user(validator), json={"refresh_token": make_refresh_token(uuid4())}
    )
    assert (response.status_code, response.json()["code"]) == (403, "FORBIDDEN")
    assert revoker.calls == []


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"all_sessions": False},
        {"refresh_token": "short"},
        {"refresh_token": "not.a.jwt-but-long-enough-to-pass"},
        {"refresh_token": make_refresh_token(USER, typ="Bearer")},
        {"refresh_token": make_refresh_token(USER, azp="other-app")},
        {"all_sessions": "yes please"},
        {"all_sessions": True, "unknown": 1},
    ],
)
async def test_invalid_logout_requests_are_400(
    client: httpx.AsyncClient, validator: FakeTokenValidator, revoker: FakeSessionRevoker, body: Any
) -> None:
    response = await client.post(LOGOUT, headers=known_user(validator), json=body)
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")
    assert revoker.calls == []


async def test_a_provider_failure_is_503(
    client: httpx.AsyncClient, validator: FakeTokenValidator, revoker: FakeSessionRevoker
) -> None:
    revoker.failure = IdentityProviderUnavailableError("down")
    response = await client.post(
        LOGOUT, headers=known_user(validator), json={"refresh_token": make_refresh_token(USER)}
    )
    assert (response.status_code, response.json()["code"]) == (503, "IDENTITY_PROVIDER_UNAVAILABLE")


async def test_a_failed_all_sessions_logout_is_503(
    client: httpx.AsyncClient, validator: FakeTokenValidator, identity: FakeIdentityProvider
) -> None:
    identity.add_user(USER, "user@clinilink.test")
    identity.failures["logout_all_sessions"] = IdentityProviderUnavailableError("down")
    response = await client.post(LOGOUT, headers=known_user(validator), json={"all_sessions": True})
    assert response.status_code == 503


async def test_the_refresh_token_never_appears_in_an_error_response(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    refresh = make_refresh_token(uuid4())
    response = await client.post(
        LOGOUT, headers=known_user(validator), json={"refresh_token": refresh}
    )
    assert response.status_code == 403
    assert refresh not in response.text


# ============================================================================ docs


async def test_openapi_documents_the_authentication_endpoints(client: httpx.AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]
    for path in (LOGIN, REGISTER):
        operation = paths[path]["get"]
        assert operation["tags"] == ["authentication"]
        assert {"200", "302", "400"} <= set(operation["responses"])
        assert {p["name"] for p in operation["parameters"]} >= {
            "redirect_uri",
            "state",
            "code_challenge",
            "format",
        }
    logout = paths[LOGOUT]["post"]
    assert {"204", "400", "401", "403", "503"} <= set(logout["responses"])
