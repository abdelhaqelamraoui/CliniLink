"""Runtime configuration, read from environment variables (never from files)."""

from __future__ import annotations

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class RelaySettings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, extra="ignore")

    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/%2F"
    outbox_exchange: str = "clinilink.events"
    outbox_dlx_exchange: str = "clinilink.dlx"
    outbox_batch_size: int = Field(default=50, ge=1, le=1000)
    outbox_poll_interval_seconds: float = Field(default=1.0, gt=0)
    outbox_max_attempts: int = Field(default=5, ge=1, le=20)
    outbox_retry_base_delay_seconds: float = Field(default=0.5, gt=0)
    outbox_consumer_name: str = "user-auth-outbox-relay"


class Settings(RelaySettings):
    ms1_database_url: str
    # The EXACT issuer string found in tokens (the public URL, see keycloak/README.md).
    keycloak_issuer: str
    # Where to fetch the signing keys from (the container-reachable URL).
    keycloak_jwks_url: str
    jwt_audience: str = "clinilink-api"
    jwt_leeway_seconds: int = Field(default=10, ge=0, le=120)
    jwks_cache_ttl_seconds: int = Field(default=600, ge=10)
    jwks_min_refresh_interval_seconds: int = Field(default=30, ge=1)
    http_timeout_seconds: float = Field(default=5.0, gt=0)

    # Keycloak Admin API (service account of the confidential client user-auth-service-admin).
    keycloak_base_url: str  # container-reachable, e.g. http://keycloak:8080
    keycloak_realm: str = "clinilink"
    keycloak_admin_client_id: str = "user-auth-service-admin"
    keycloak_admin_client_secret: SecretStr = Field(validation_alias="MS1_KC_ADMIN_CLIENT_SECRET")

    # Shared secret that protects /internal/v1 (service-to-service calls). At least 24 characters.
    # Kept for manual and operational use; services authenticate with service-account tokens.
    internal_api_key: SecretStr = Field(validation_alias="MS1_INTERNAL_API_KEY", min_length=24)
    # Keycloak clients (comma-separated) whose service-account tokens may call /internal/v1.
    internal_client_ids: str = "notification-service"

    # Static role-to-permission policy (shared/policy/role-permissions.yaml).
    policy_file: str

    # Authentication endpoints (login / register / logout). Comma-separated lists.
    auth_client_id: str = "clinilink-web"
    auth_allowed_redirect_uris: str = (
        "http://localhost:5173/*,http://localhost:3000/*,http://localhost:3001/*"
    )
    auth_logout_client_ids: str = "clinilink-web"

    app_env: str = "dev"

    @property
    def docs_enabled(self) -> bool:
        return self.app_env == "dev"


def load_relay_settings() -> RelaySettings:
    return RelaySettings()


def load_settings() -> Settings:
    return Settings()


def split_csv(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in value.split(",") if item.strip())