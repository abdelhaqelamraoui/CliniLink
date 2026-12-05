from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from src.application.auth_redirect import (
    AuthorizationRequest,
    AuthRedirectConfig,
    AuthRedirectService,
)
from src.domain.errors import InvalidValueError

ISSUER = "http://localhost:8080/realms/clinilink"
CHALLENGE = "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def service(*patterns: str) -> AuthRedirectService:
    return AuthRedirectService(
        AuthRedirectConfig(
            issuer=ISSUER,
            client_id="clinilink-web",
            allowed_redirect_uris=patterns or ("http://localhost:5173/*",),
        )
    )


def request(**overrides: str | None) -> AuthorizationRequest:
    values: dict[str, str | None] = {
        "redirect_uri": "http://localhost:5173/callback",
        "state": "state-12345678",
        "code_challenge": CHALLENGE,
        **overrides,
    }
    return AuthorizationRequest(**values)  # type: ignore[arg-type]


def test_login_url_carries_the_pkce_parameters() -> None:
    url = service().login_url(request(nonce="nonce-12345678", ui_locales="fr"))

    parts = urlsplit(url)
    assert (
        f"{parts.scheme}://{parts.netloc}{parts.path}" == f"{ISSUER}/protocol/openid-connect/auth"
    )
    assert {key: value[0] for key, value in parse_qs(parts.query).items()} == {
        "response_type": "code",
        "client_id": "clinilink-web",
        "redirect_uri": "http://localhost:5173/callback",
        "scope": "openid profile email",
        "state": "state-12345678",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "nonce": "nonce-12345678",
        "ui_locales": "fr",
    }


def test_registration_url_uses_the_registration_endpoint() -> None:
    url = service().registration_url(request())
    assert urlsplit(url).path == "/realms/clinilink/protocol/openid-connect/registrations"


def test_a_trailing_slash_on_the_issuer_is_harmless() -> None:
    url = AuthRedirectService(
        AuthRedirectConfig(ISSUER + "/", "clinilink-web", ("http://localhost:5173/*",))
    ).login_url(request())
    assert urlsplit(url).path == "/realms/clinilink/protocol/openid-connect/auth"


@pytest.mark.parametrize(
    "uri",
    [
        "http://evil.example/callback",
        "http://localhost:5173.evil.com/callback",
        "http://localhost:51730/callback",
        "https://localhost:5173/callback",
        "http://user@localhost:5173/callback",
        "http://localhost:5173/callback#fragment",
        "javascript:alert(1)",
        "//localhost:5173/callback",
        "/callback",
        "http://localhost:5173/" + "a" * 2100,
    ],
)
def test_redirect_uris_outside_the_allow_list_are_rejected(uri: str) -> None:
    with pytest.raises(InvalidValueError) as error:
        service().login_url(request(redirect_uri=uri))
    assert error.value.field == "redirect_uri"


def test_exact_patterns_match_only_exactly() -> None:
    exact = service("https://app.clinilink.test/callback")
    assert exact.login_url(request(redirect_uri="https://app.clinilink.test/callback"))
    with pytest.raises(InvalidValueError):
        exact.login_url(request(redirect_uri="https://app.clinilink.test/callback/other"))


@pytest.mark.parametrize(
    "scope", ["openid", "openid email", "email openid profile", "openid openid profile"]
)
def test_allowed_scopes_are_accepted_and_deduplicated(scope: str) -> None:
    url = service().login_url(request(scope=scope))
    returned = parse_qs(urlsplit(url).query)["scope"][0].split()
    assert "openid" in returned
    assert len(returned) == len(set(returned))


@pytest.mark.parametrize("scope", ["", "profile", "openid offline_access", "openid admin", "email"])
def test_forbidden_scopes_are_rejected(scope: str) -> None:
    with pytest.raises(InvalidValueError) as error:
        service().login_url(request(scope=scope))
    assert error.value.field == "scope"


@pytest.mark.parametrize(
    "patterns",
    [(), ("ftp://x/*",), ("http://localhost:5173*",), ("http://*/callback",), ("http://a/*/*",)],
)
def test_unsafe_configuration_is_refused_at_startup(patterns: tuple[str, ...]) -> None:
    with pytest.raises(InvalidValueError):
        AuthRedirectConfig(ISSUER, "clinilink-web", patterns)
