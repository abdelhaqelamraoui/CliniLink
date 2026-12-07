"""Logout use case. Authentication itself stays in Keycloak."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from enum import StrEnum

from src.application.auth import Principal, SessionRevoker
from src.application.identity import IdentityProvider
from src.domain.errors import ForbiddenOperationError, InvalidValueError


@dataclass(frozen=True, slots=True)
class RefreshTokenInfo:
    subject: str
    client_id: str


class LogoutScope(StrEnum):
    SESSION = "session"
    ALL_SESSIONS = "all_sessions"


def inspect_refresh_token(token: str) -> RefreshTokenInfo:
    """Read the claims of a refresh token WITHOUT verifying it: Keycloak verifies it on revoke.

    Used only to check that the token belongs to the caller and to a known client.
    """
    invalid = InvalidValueError("refresh_token", "is not a valid refresh token")
    parts = token.split(".")
    if len(parts) != 3:
        raise invalid
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except ValueError as error:  # bad base64, bad UTF-8 and bad JSON are all ValueErrors
        raise invalid from error
    if not isinstance(payload, dict) or payload.get("typ") != "Refresh":
        raise invalid
    subject, client_id = payload.get("sub"), payload.get("azp")
    if not isinstance(subject, str) or not isinstance(client_id, str):
        raise invalid
    return RefreshTokenInfo(subject=subject, client_id=client_id)


async def log_out(
    principal: Principal,
    *,
    refresh_token: str | None,
    all_sessions: bool,
    identity: IdentityProvider,
    revoker: SessionRevoker,
    allowed_client_ids: frozenset[str],
) -> LogoutScope:
    if all_sessions:
        await identity.logout_all_sessions(principal.user_id)
        return LogoutScope.ALL_SESSIONS

    if refresh_token is None:
        raise InvalidValueError(
            "refresh_token", "send a refresh_token, or set all_sessions to true"
        )
    info = inspect_refresh_token(refresh_token)
    if info.subject.lower() != str(principal.user_id):
        raise ForbiddenOperationError("the refresh token does not belong to the caller")
    if info.client_id not in allowed_client_ids:
        raise InvalidValueError("refresh_token", "was issued to an unsupported client")
    await revoker.revoke(client_id=info.client_id, refresh_token=refresh_token)
    return LogoutScope.SESSION
