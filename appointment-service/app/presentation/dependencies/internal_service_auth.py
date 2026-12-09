
import hmac
import os
from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


bearer_scheme = HTTPBearer(auto_error=False)

SERVICE_TOKEN_ENV_VARS = {
    "ms2": "MS2_INTERNAL_TOKEN",
    "ms5": "MS5_INTERNAL_TOKEN",
}


def require_internal_service(service_name: str) -> Callable:
    """Require a valid bearer token belonging to the named service."""

    if service_name not in SERVICE_TOKEN_ENV_VARS:
        raise ValueError(f"Unsupported internal service: {service_name}")

    environment_variable = SERVICE_TOKEN_ENV_VARS[service_name]

    def verify_service_token(
        credentials: HTTPAuthorizationCredentials | None = Depends(
            bearer_scheme
        ),
    ) -> str:
        expected_token = os.getenv(environment_variable)

        if not expected_token or len(expected_token) < 32:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Authentication for {service_name.upper()} "
                    "is not configured correctly."
                ),
            )

        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Internal service credentials are required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not hmac.compare_digest(
            credentials.credentials,
            expected_token,
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid internal service credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return service_name

    return verify_service_token
