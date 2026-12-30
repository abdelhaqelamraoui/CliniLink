"""Settings, from environment variables or .env."""

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "medical-records-service"

    # PostgreSQL owned by this service. DATABASE_URL wins over the RECORDS_DB_* parts.
    database_url: str | None = None
    db_user: str = Field(default="medical_user", validation_alias=AliasChoices("RECORDS_DB_USER"))
    db_password: str = Field(
        default="local_dev_password", validation_alias=AliasChoices("RECORDS_DB_PASSWORD")
    )
    db_name: str = Field(
        default="medical_records_db", validation_alias=AliasChoices("RECORDS_DB_NAME")
    )
    db_host: str = Field(default="localhost", validation_alias=AliasChoices("RECORDS_DB_HOST"))
    db_port: int = Field(default=5439, validation_alias=AliasChoices("RECORDS_DB_PORT"))

    # RabbitMQ: publishes report.created, consumes appointment.completed (definitions.json).
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    events_exchange: str = "clinilink.events"
    completed_queue: str = "medical-records-service.appointment-completed"
    rabbitmq_prefetch: int = 10
    messaging_enabled: bool = True
    outbox_poll_seconds: float = 1.0

    # Keycloak access tokens (through the gateway).
    auth_jwks_url: str | None = None
    auth_issuer: str | None = None
    auth_audience: str = "clinilink-api"

    # appointment-service, called directly with this service's Keycloak service account.
    appointment_url: str = "http://localhost:8003"
    keycloak_token_url: str = "http://localhost:8080/realms/clinilink/protocol/openid-connect/token"
    keycloak_client_id: str = "medical-records-service"
    keycloak_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("RECORDS_KC_CLIENT_SECRET", "KEYCLOAK_CLIENT_SECRET"),
    )
    http_timeout_seconds: float = 3.0
    # Set: visits are checked with .../verify-completion (feature/appointment-service), whose
    # MS5_INTERNAL_TOKEN has the same value. Empty: with .../appointments/{id} (master).
    ms5_internal_token: str | None = None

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
