"""Authentication endpoints: thin helpers around the Keycloak-hosted pages.

MS1 never handles a password. Keycloak shows the login and registration pages and issues the
tokens; the client app runs Authorization Code + PKCE.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Response
from fastapi.responses import JSONResponse, RedirectResponse

from src.application.auth import Principal, SessionRevoker
from src.application.auth_redirect import AuthRedirectService
from src.application.identity import IdentityProvider
from src.application.session import log_out
from src.domain.errors import InvalidValueError
from src.interfaces.api.auth_dependencies import (
    AuthorizeQuery,
    authorize_query,
    get_auth_redirects,
    get_session_revoker,
)
from src.interfaces.api.auth_schemas import AuthorizationUrlResponse, LogoutRequest
from src.interfaces.api.dependencies import Container, get_container, get_identity, get_principal
from src.interfaces.api.schemas import ProblemDetails

logger = logging.getLogger(__name__)

_PROBLEM: dict[str, Any] = {"model": ProblemDetails, "media_type": "application/problem+json"}
_NO_STORE = {"Cache-Control": "no-store"}

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

AuthorizeDep = Annotated[AuthorizeQuery, Depends(authorize_query)]
RedirectsDep = Annotated[AuthRedirectService, Depends(get_auth_redirects)]

_FLOW = (
    "\n\nMS1 never sees a password: Keycloak shows its own page. The client app generates a "
    "`state` and a PKCE `code_verifier` (keeps it) and sends `base64url(SHA-256(verifier))` as "
    "`code_challenge`. After the redirect back to `redirect_uri?code=...&state=...`, the client "
    "exchanges the code at Keycloak's token endpoint with its `code_verifier`, and then calls "
    "`POST /api/v1/users/me`."
)
_REDIRECT_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"model": AuthorizationUrlResponse, "description": "`format=json`: the URL as JSON"},
    302: {
        "description": "Redirect to the Keycloak page",
        "headers": {"Location": {"description": "The Keycloak URL", "schema": {"type": "string"}}},
    },
    400: {**_PROBLEM, "description": "Invalid parameter (redirect URI not allowed, scope, ...)"},
}


def _answer(url: str, response_format: str) -> Response:
    if response_format == "json":
        return JSONResponse({"authorization_url": url}, headers=_NO_STORE)
    return RedirectResponse(url, status_code=302, headers=_NO_STORE)


@router.get(
    "/login",
    status_code=302,
    response_model=None,
    summary="Start the Keycloak login (redirect)",
    description="Public. Redirects the browser to Keycloak's login page." + _FLOW,
    responses=_REDIRECT_RESPONSES,
)
async def login(params: AuthorizeDep, redirects: RedirectsDep) -> Response:
    return _answer(redirects.login_url(params.request), params.response_format)


@router.get(
    "/register",
    status_code=302,
    response_model=None,
    summary="Start the Keycloak self-registration (redirect)",
    description=(
        "Public. Redirects the browser to Keycloak's registration page. A new account gets the "
        "PATIENT role and must verify its e-mail address (a mail is sent) before the first "
        "login completes." + _FLOW
    ),
    responses=_REDIRECT_RESPONSES,
)
async def register(params: AuthorizeDep, redirects: RedirectsDep) -> Response:
    return _answer(redirects.registration_url(params.request), params.response_format)


@router.post(
    "/logout",
    status_code=204,
    response_class=Response,
    summary="Log out: end the Keycloak session(s)",
    description=(
        "Needs a bearer access token. Send `refresh_token` to end that session, or "
        "`all_sessions: true` to end every session of the caller. The refresh token must belong "
        "to the caller. Repeating the call is harmless.\n\n"
        "**The access token stays valid until it expires (at most 5 minutes).** The client must "
        "discard its tokens now."
    ),
    responses={
        400: {
            **_PROBLEM,
            "description": "Neither `refresh_token` nor `all_sessions`, or an invalid token",
        },
        401: {**_PROBLEM, "description": "Missing, invalid or expired access token"},
        403: {**_PROBLEM, "description": "The refresh token belongs to somebody else"},
        503: {**_PROBLEM, "description": "Identity provider unavailable"},
    },
)
async def logout(
    principal: Annotated[Principal, Depends(get_principal)],
    container: Annotated[Container, Depends(get_container)],
    identity: Annotated[IdentityProvider, Depends(get_identity)],
    revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    body: Annotated[LogoutRequest | None, Body()] = None,
) -> Response:
    if body is None:
        raise InvalidValueError("body", "send a refresh_token, or all_sessions=true")
    scope = await log_out(
        principal,
        refresh_token=body.refresh_token,
        all_sessions=body.all_sessions,
        identity=identity,
        revoker=revoker,
        allowed_client_ids=container.logout_client_ids,
    )
    logger.info("logout: user=%s scope=%s", principal.user_id, scope.value)
    return Response(status_code=204)
