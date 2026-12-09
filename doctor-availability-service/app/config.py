"""Settings, from environment variables or .env."""

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    service_name: str = "doctor-availability-service"

    # PostgreSQL owned by this service. DATABASE_URL wins over the DOCTOR_DB_* parts.
    database_url: str | None = None
    db_user: str = Field(
        default="doctor_user",
        validation_alias=AliasChoices("DOCTOR_DB_USER", "db_user"),
    )
    db_password: str = Field(
        default="local_dev_password",
        validation_alias=AliasChoices("DOCTOR_DB_PASSWORD", "db_password"),
    )
    db_name: str = Field(
        default="doctor_db", validation_alias=AliasChoices("DOCTOR_DB_NAME", "db_name")
    )
    db_host: str = Field(
        default="localhost", validation_alias=AliasChoices("DOCTOR_DB_HOST", "db_host")
    )
    db_port: int = Field(
        default=5436, validation_alias=AliasChoices("DOCTOR_DB_PORT", "db_port")
    )

    # RabbitMQ: queues and bindings come from message-broker/definitions.json.
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    events_exchange: str = "clinilink.events"
    appointment_queue: str = "doctor-availability-service.appointment-events"
    rating_queue: str = "doctor-availability-service.doctor-rated"
    rabbitmq_prefetch: int = 10
    messaging_enabled: bool = True
    outbox_poll_seconds: float = 1.0

    # Keycloak access tokens (public API, through the gateway; and service accounts on
    # /internal).
    auth_jwks_url: str | None = None
    auth_issuer: str | None = None
    auth_audience: str = "clinilink-api"
    # Keycloak clients (comma-separated) whose service-account tokens may call
    # /internal/v1.
    internal_client_ids: str = "appointment-service"

    # Dates and times of slots are clinic-local wall-clock values.
    clinic_timezone: str = "Europe/Paris"
    default_slot_minutes: int = 30
    max_slot_days: int = 60

    # Dev only: create the demo facilities and doctors at start-up (idempotent).
    seed_dev_data: bool = False

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def clinic_tz(self) -> ZoneInfo:
        return ZoneInfo(self.clinic_timezone)

    @property
    def internal_clients(self) -> frozenset[str]:
        return frozenset(
            c.strip() for c in self.internal_client_ids.split(",") if c.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
