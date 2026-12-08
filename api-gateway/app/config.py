"""Gateway settings, read from environment variables (and api-gateway/.env when present)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    log_level: str = "INFO"

    # JWT validation. The issuer is the exact `iss` in tokens (the browser-facing Keycloak URL);
    # the JWKS URL is where the gateway fetches the signing keys (the container-facing URL).
    keycloak_issuer: str = "http://localhost:8080/realms/clinilink"
    keycloak_jwks_url: str = "http://keycloak:8080/realms/clinilink/protocol/openid-connect/certs"
    jwt_audience: str = "clinilink-api"
    jwt_leeway_seconds: int = Field(default=10, ge=0)
    jwks_cache_seconds: int = Field(default=300, gt=0)

    # Rate limiting per user (token subject) or, without a valid token, per client IP.
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(default=120, gt=0)
    rate_limit_window_seconds: int = Field(default=60, gt=0)

    # Request validation: largest accepted request body.
    max_request_body_bytes: int = Field(default=1_048_576, gt=0)

    # Upstream services, as reached over the private Docker network. A URL may carry a path: the
    # part of the public path after /api/v1 is appended to it (e.g. /doctors/42 ->
    # http://doctor-availability-service:8000/api/v1/doctors/42).
    user_auth_service_url: str = "http://user-auth-service:8000/api/v1"
    doctor_availability_service_url: str = "http://doctor-availability-service:8000/api/v1"
    appointment_service_url: str = "http://appointment-service:8000/api/v1"
    queue_resource_service_url: str = "http://queue-resource-service:8000/api/v1"
    medical_records_service_url: str = "http://medical-records-service:8000/api/v1"
    feedback_service_url: str = "http://feedback-service:8000/api/v1"
    notification_service_url: str = "http://notification-service:8007"

    # Gateway -> service calls: bounded timeout, retries only for safe (read) methods.
    upstream_timeout_seconds: float = Field(default=2.0, gt=0)
    upstream_max_retries: int = Field(default=2, ge=0, le=5)
    upstream_retry_backoff_seconds: float = Field(default=0.1, ge=0)

    # Browser clients on another origin (comma-separated). Empty disables CORS.
    cors_allowed_origins: str = ""

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
