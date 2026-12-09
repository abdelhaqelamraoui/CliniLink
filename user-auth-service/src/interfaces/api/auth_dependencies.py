"""Dependencies of the authentication endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Query

from src.application.auth import SessionRevoker
from src.application.auth_redirect import DEFAULT_SCOPE, AuthorizationRequest, AuthRedirectService
from src.interfaces.api.dependencies import Container, get_container


def get_auth_redirects(
    container: Annotated[Container, Depends(get_container)],
) -> AuthRedirectService:
    if container.auth_redirects is None:
        raise RuntimeError("no authentication redirect service is configured")
    return container.auth_redirects


def get_session_revoker(
    container: Annotated[Container, Depends(get_container)],
) -> SessionRevoker:
    if container.session_revoker is None:
        raise RuntimeError("no session revoker is configured")
    return container.session_revoker


@dataclass(frozen=True, slots=True)
class AuthorizeQuery:
    request: AuthorizationRequest
    response_format: Literal["redirect", "json"]


def authorize_query(
    redirect_uri: Annotated[
        str,
        Query(
            max_length=2048,
            description="Where Keycloak sends the browser back. Must match the allow-list.",
            examples=["http://localhost:5173/callback"],
        ),
    ],
    state: Annotated[
        str,
        Query(
            min_length=8,
            max_length=256,
            pattern=r"^[A-Za-z0-9._~\-]+$",
            description="Random value chosen by the client (CSRF protection). Returned unchanged.",
        ),
    ],
    code_challenge: Annotated[
        str,
        Query(
            min_length=43,
            max_length=128,
            pattern=r"^[A-Za-z0-9_\-]+$",
            description="PKCE challenge: base64url(SHA-256(code_verifier)), no padding.",
        ),
    ],
    code_challenge_method: Annotated[
        Literal["S256"], Query(description="Only S256 is supported.")
    ] = "S256",
    scope: Annotated[
        str,
        Query(
            max_length=100,
            description="Space-separated: openid (required), profile, email.",
        ),
    ] = DEFAULT_SCOPE,
    nonce: Annotated[
        str | None,
        Query(min_length=8, max_length=256, pattern=r"^[A-Za-z0-9._~\-]+$"),
    ] = None,
    ui_locales: Annotated[
        Literal["en", "fr", "ar"] | None, Query(description="Language of the Keycloak page.")
    ] = None,
    response_format: Annotated[
        Literal["redirect", "json"],
        Query(
            alias="format",
            description="`redirect` answers 302; `json` returns the URL in a JSON body.",
        ),
    ] = "redirect",
) -> AuthorizeQuery:
    del code_challenge_method  # validated by the Literal: S256 is the only accepted value
    return AuthorizeQuery(
        request=AuthorizationRequest(
            redirect_uri=redirect_uri,
            state=state,
            code_challenge=code_challenge,
            scope=scope,
            nonce=nonce,
            ui_locales=ui_locales,
        ),
        response_format=response_format,
    )
