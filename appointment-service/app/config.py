"""Settings, from environment variables or .env."""

from datetime import timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.application.policy import SchedulingPolicy


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    service_name: str = "appointment-service"

    # PostgreSQL owned by this service. DATABASE_URL wins over the APPOINTMENT_DB_*
    # parts.
    database_url: str | None = None
    db_user: str = Field(
        default="appointment_user", validation_alias=AliasChoices("APPOINTMENT_DB_USER")
    )
    db_password: str = Field(
        default="local_dev_password",
        validation_alias=AliasChoices("APPOINTMENT_DB_PASSWORD"),
    )
    db_name: str = Field(
        default="appointment_db", validation_alias=AliasChoices("APPOINTMENT_DB_NAME")
    )
    db_host: str = Field(
        default="localhost", validation_alias=AliasChoices("APPOINTMENT_DB_HOST")
    )
    db_port: int = Field(
        default=5437, validation_alias=AliasChoices("APPOINTMENT_DB_PORT")
    )
    sql_echo: bool = False

    # RabbitMQ: queues and bindings come from message-broker/definitions.json.
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    events_exchange: str = "clinilink.events"
    absence_queue: str = "appointment-service.doctor-absence"
    rabbitmq_prefetch: int = 10
    messaging_enabled: bool = True
    outbox_poll_seconds: float = 1.0
    jobs_enabled: bool = True
    jobs_interval_seconds: float = 60.0

    # Keycloak access tokens (public API through the gateway; service accounts on
    # /internal).
    auth_jwks_url: str | None = None
    auth_issuer: str | None = None
    auth_audience: str = "clinilink-api"
    # Keycloak clients (comma-separated) whose service-account tokens may call
    # /internal/v1.
    internal_client_ids: str = "feedback-service,medical-records-service"

    # doctor-availability-service, called directly on the network with this service's
    # own
    # Keycloak service account (client credentials).
    doctor_availability_url: str = "http://localhost:8002"
    keycloak_token_url: str = (
        "http://localhost:8080/realms/clinilink/protocol/openid-connect/token"
    )
    keycloak_client_id: str = "appointment-service"
    keycloak_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "APPOINTMENT_KC_CLIENT_SECRET", "KEYCLOAK_CLIENT_SECRET"
        ),
    )
    http_timeout_seconds: float = 3.0

    # Scheduling rules.
    clinic_timezone: str = "Europe/Paris"
    min_notice_minutes: int = 120
    unfinished_grace_minutes: int = 240

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def internal_clients(self) -> frozenset[str]:
        return frozenset(
            c.strip() for c in self.internal_client_ids.split(",") if c.strip()
        )

    def policy(self) -> SchedulingPolicy:
        return SchedulingPolicy(
            clinic_tz=ZoneInfo(self.clinic_timezone),
            min_notice=timedelta(minutes=self.min_notice_minutes),
            unfinished_grace=timedelta(minutes=self.unfinished_grace_minutes),
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
