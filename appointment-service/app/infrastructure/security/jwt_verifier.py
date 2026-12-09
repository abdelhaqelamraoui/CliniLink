from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import (
    InvalidTokenError,
    PyJWKClientConnectionError,
    PyJWKClientError,
)


class InvalidAccessTokenError(Exception):
    """Raised when an access token cannot be verified."""


class AuthenticationServiceUnavailableError(Exception):
    """Raised when the identity provider cannot be reached."""


class JWTVerifier:
    """Verify access tokens issued by the configured identity provider."""

    def __init__(
        self,
        issuer: str,
        audience: str,
        jwks_url: str,
        algorithms: tuple[str, ...] = ("RS256",),
        leeway_seconds: int = 30,
        jwks_client: Any | None = None,
    ) -> None:
        if not issuer.strip():
            raise ValueError("JWT issuer must not be empty")

        if not audience.strip():
            raise ValueError("JWT audience must not be empty")

        if not jwks_url.strip():
            raise ValueError("JWT JWKS URL must not be empty")

        if not algorithms:
            raise ValueError("At least one JWT algorithm is required")

        if leeway_seconds < 0:
            raise ValueError("JWT leeway must not be negative")

        self.issuer = issuer
        self.audience = audience
        self.algorithms = algorithms
        self.leeway_seconds = leeway_seconds
        self.jwks_client = jwks_client or PyJWKClient(jwks_url)

    def verify(self, token: str) -> dict[str, Any]:
        """Verify signature, issuer, audience and required claims."""

        try:
            signing_key = (
                self.jwks_client
                .get_signing_key_from_jwt(token)
                .key
            )

            claims = jwt.decode(
                token,
                signing_key,
                algorithms=list(self.algorithms),
                issuer=self.issuer,
                audience=self.audience,
                leeway=self.leeway_seconds,
                options={
                    "require": ["exp", "iat", "sub"],
                },
            )

        except PyJWKClientConnectionError as exc:
            raise AuthenticationServiceUnavailableError(
                "The identity provider's signing keys are unavailable."
            ) from exc

        except (PyJWKClientError, InvalidTokenError) as exc:
            raise InvalidAccessTokenError(
                "The access token is invalid."
            ) from exc

        subject = claims.get("sub")

        if not isinstance(subject, str) or not subject.strip():
            raise InvalidAccessTokenError(
                "The access token has no valid subject."
            )

        return claims