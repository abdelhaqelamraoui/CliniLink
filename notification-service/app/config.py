from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "notification-service"

    # Notification DB (PostgreSQL)
    database_url: str = "postgresql+asyncpg://notification:notification@localhost:5435/notification_db"

    # Message broker (RabbitMQ). The queues and their bindings are declared by
    # message-broker/definitions.json; this service only consumes from them.
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    appointment_queue: str = "notification-service.appointment-events"
    doctor_absence_queue: str = "notification-service.doctor-absence"
    report_queue: str = "notification-service.report-events"
    rabbitmq_prefetch: int = 10
    consumer_enabled: bool = True

    # Appointment dates and times in events are clinic-local wall-clock values.
    clinic_timezone: str = "Europe/Paris"

    # Keycloak access tokens on the REST API (forwarded by the API gateway).
    auth_jwks_url: str | None = None  # e.g. http://keycloak:8080/realms/clinilink/protocol/openid-connect/certs
    auth_issuer: str | None = None  # the public issuer, e.g. http://localhost:8080/realms/clinilink
    auth_audience: str = "clinilink-api"

    # Contact details from user-auth-service, called with this service's Keycloak service account.
    user_auth_url: str = "http://localhost:8000"
    keycloak_token_url: str = "http://localhost:8080/realms/clinilink/protocol/openid-connect/token"
    keycloak_client_id: str = "notification-service"
    keycloak_client_secret: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("NOTIFICATION_KC_CLIENT_SECRET", "keycloak_client_secret"),
    )
    contact_cache_seconds: int = 300
    http_timeout_seconds: float = 3.0

    # Email provider (SMTP, simulated locally with Mailpit)
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False
    mail_from: str = "CliniLink <no-reply@clinilink.local>"

    # Reminders: hours before the appointment, comma separated (e.g. "24,2")
    reminder_offsets_hours: str = "24,2"

    # Dispatcher / retry (NFR3)
    dispatch_interval_seconds: float = 5.0
    dispatch_batch_size: int = 50
    max_retries: int = 5
    retry_base_delay_seconds: int = 30   # exponential backoff: base * 2^(retryCount-1)
    scheduler_enabled: bool = True

    @property
    def reminder_offsets(self) -> list[int]:
        return [int(h) for h in self.reminder_offsets_hours.split(",") if h.strip()]

    @property
    def clinic_tz(self) -> ZoneInfo:
        return ZoneInfo(self.clinic_timezone)

    @property
    def queues(self) -> list[str]:
        return [self.appointment_queue, self.doctor_absence_queue, self.report_queue]


@lru_cache
def get_settings() -> Settings:
    return Settings()
