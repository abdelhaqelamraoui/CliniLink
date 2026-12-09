"""Settings, from environment variables or .env."""

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "feedback-service"

    # PostgreSQL owned by this service. DATABASE_URL wins over the FEEDBACK_DB_* parts.
    database_url: str | None = None
    db_user: str = Field(default="feedback_user", validation_alias=AliasChoices("FEEDBACK_DB_USER"))
    db_password: str = Field(
        default="local_dev_password", validation_alias=AliasChoices("FEEDBACK_DB_PASSWORD")
    )
    db_name: str = Field(default="feedback_db", validation_alias=AliasChoices("FEEDBACK_DB_NAME"))
    db_host: str = Field(default="localhost", validation_alias=AliasChoices("FEEDBACK_DB_HOST"))
    db_port: int = Field(default=5438, validation_alias=AliasChoices("FEEDBACK_DB_PORT"))

    # RabbitMQ: doctor.rated is published to clinilink.events (definitions.json).
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    events_exchange: str = "clinilink.events"
    messaging_enabled: bool = True
    outbox_poll_seconds: float = 1.0

    # Keycloak access tokens (through the gateway).
    auth_jwks_url: str | None = None
    auth_issuer: str | None = None
    auth_audience: str = "clinilink-api"

    # appointment-service, called directly with this service's Keycloak service account.
    appointment_url: str = "http://localhost:8003"
    keycloak_token_url: str = "http://localhost:8080/realms/clinilink/protocol/openid-connect/token"
    keycloak_client_id: str = "feedback-service"
    keycloak_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("FEEDBACK_KC_CLIENT_SECRET", "KEYCLOAK_CLIENT_SECRET"),
    )
    http_timeout_seconds: float = 3.0

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
