"""Builds the Keycloak authorization URLs for login and registration (Authorization Code + PKCE).

Stateless: the client keeps its PKCE verifier. MS1 only validates the request and builds the URL.
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

from src.domain.errors import InvalidValueError

AUTH_PATH = "/protocol/openid-connect/auth"
REGISTRATION_PATH = "/protocol/openid-connect/registrations"
DEFAULT_SCOPE = "openid profile email"

_ALLOWED_SCOPES = frozenset({"openid", "profile", "email"})
_MAX_REDIRECT_URI_LENGTH = 2048


@dataclass(frozen=True, slots=True)
class AuthRedirectConfig:
    issuer: str  # the PUBLIC issuer, e.g. http://localhost:8080/realms/clinilink
    client_id: str
    allowed_redirect_uris: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.allowed_redirect_uris:
            raise InvalidValueError("auth_allowed_redirect_uris", "at least one entry is required")
        for pattern in self.allowed_redirect_uris:
            wildcards = pattern.count("*")
            valid_wildcard = wildcards == 0 or (wildcards == 1 and pattern.endswith("/*"))
            if not pattern.startswith(("http://", "https://")) or not valid_wildcard:
                raise InvalidValueError(
                    "auth_allowed_redirect_uris",
                    "entries must be http(s) URLs; a wildcard is only allowed as a final '/*'",
                )


@dataclass(frozen=True, slots=True)
class AuthorizationRequest:
    redirect_uri: str
    state: str
    code_challenge: str  # S256 is the only supported method
    scope: str = DEFAULT_SCOPE
    nonce: str | None = None
    ui_locales: str | None = None


class AuthRedirectService:
    def __init__(self, config: AuthRedirectConfig) -> None:
        self._config = config
        self._issuer = config.issuer.rstrip("/")

    def login_url(self, request: AuthorizationRequest) -> str:
        return self._build(AUTH_PATH, request)

    def registration_url(self, request: AuthorizationRequest) -> str:
        return self._build(REGISTRATION_PATH, request)

    def _build(self, path: str, request: AuthorizationRequest) -> str:
        self._check_redirect_uri(request.redirect_uri)
        params = [
            ("response_type", "code"),
            ("client_id", self._config.client_id),
            ("redirect_uri", request.redirect_uri),
            ("scope", self._normalise_scope(request.scope)),
            ("state", request.state),
            ("code_challenge", request.code_challenge),
            ("code_challenge_method", "S256"),
        ]
        if request.nonce:
            params.append(("nonce", request.nonce))
        if request.ui_locales:
            params.append(("ui_locales", request.ui_locales))
        return f"{self._issuer}{path}?{urlencode(params)}"

    @staticmethod
    def _normalise_scope(scope: str) -> str:
        tokens = list(dict.fromkeys(scope.split()))
        if "openid" not in tokens or not set(tokens) <= _ALLOWED_SCOPES:
            raise InvalidValueError(
                "scope", "must include 'openid' and only use: openid, profile, email"
            )
        return " ".join(tokens)

    def _check_redirect_uri(self, uri: str) -> None:
        parts = urlsplit(uri)
        well_formed = (
            len(uri) <= _MAX_REDIRECT_URI_LENGTH
            and parts.scheme in ("http", "https")
            and bool(parts.netloc)
            and parts.username is None
            and not parts.fragment
        )
        if not well_formed or not any(
            self._matches(uri, p) for p in self._config.allowed_redirect_uris
        ):
            raise InvalidValueError("redirect_uri", "is not an allowed redirect URI")

    @staticmethod
    def _matches(uri: str, pattern: str) -> bool:
        if pattern.endswith("*"):
            return uri.startswith(pattern[:-1])
        return uri == pattern
