"""HTTP DTOs of the authentication endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class AuthorizationUrlResponse(BaseModel):
    authorization_url: str = Field(
        description="Open this URL in the browser: Keycloak shows its own page."
    )


class LogoutRequest(BaseModel):
    """Send `refresh_token` to end one session, or `all_sessions: true` to end every session."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str | None = Field(
        default=None,
        min_length=20,
        max_length=8192,
        description="The refresh token of the session to end. It must belong to the caller.",
    )
    all_sessions: bool = Field(
        default=False,
        description="End every Keycloak session of the caller (all devices). "
        "Takes precedence over `refresh_token`.",
    )
