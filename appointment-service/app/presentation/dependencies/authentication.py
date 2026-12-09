
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from app.infrastructure.security.jwt_verifier import (
    AuthenticationServiceUnavailableError,
    InvalidAccessTokenError,
    JWTVerifier,
)
from app.presentation.security.authenticated_user import (
    AuthenticatedUser,
)


ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
load_dotenv(ENV_FILE)

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def get_jwt_verifier() -> JWTVerifier:
    """Create a cached verifier using the configured identity provider."""

    issuer = os.getenv("JWT_ISSUER")
    audience = os.getenv("JWT_AUDIENCE")
    jwks_url = os.getenv("JWT_JWKS_URL")

    if not issuer or not audience or not jwks_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured.",
        )

    try:
        leeway_seconds = int(
            os.getenv("JWT_LEEWAY_SECONDS", "30")
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT_LEEWAY_SECONDS must be an integer.",
        ) from exc

    if leeway_seconds < 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT_LEEWAY_SECONDS must not be negative.",
        )

    return JWTVerifier(
        issuer=issuer,
        audience=audience,
        jwks_url=jwks_url,
        algorithms=("RS256",),
        leeway_seconds=leeway_seconds,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    verifier: JWTVerifier = Depends(get_jwt_verifier),
) -> AuthenticatedUser:
    """Verify the bearer token and return the authenticated identity."""

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials are required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = verifier.verify(credentials.credentials)

    except AuthenticationServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is unavailable.",
        ) from exc

    except InvalidAccessTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return AuthenticatedUser(
        subject=claims["sub"],
        claims=claims,
    )
