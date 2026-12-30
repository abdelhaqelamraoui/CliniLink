from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Notification DB (PostgreSQL)
    database_url: str = "postgresql+asyncpg://notification:notification@localhost:5435/notification_db"

    # Message broker. The queues are declared in message-broker/definitions.json.
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    appointment_queue: str = "notification-service.appointment-events"
    doctor_absence_queue: str = "notification-service.doctor-absence"

    # Dates and times in events are clinic-local.
    clinic_timezone: str = "Europe/Paris"

    # Names and email addresses come from user-auth-service (Keycloak service account).
    user_auth_url: str = "http://localhost:8000"
    keycloak_token_url: str = "http://localhost:8080/realms/clinilink/protocol/openid-connect/token"
    keycloak_client_id: str = "notification-service"
    keycloak_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("NOTIFICATION_KC_CLIENT_SECRET", "keycloak_client_secret"),
    )

    # Email provider (SMTP, simulated locally with Mailpit)
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = False
    mail_from: str = "CliniLink <no-reply@clinilink.local>"

    # Reminders: hours before the appointment
    reminder_offsets_hours: str = "24,2"

    # Sending and retries (NFR3)
    dispatch_interval_seconds: float = 5.0
    max_retries: int = 5
    retry_base_delay_seconds: int = 30  # wait base * 2^(retryCount-1) before the next try

    @property
    def reminder_offsets(self) -> list[int]:
        return [int(h) for h in self.reminder_offsets_hours.split(",") if h.strip()]

    @property
    def clinic_tz(self) -> ZoneInfo:
        return ZoneInfo(self.clinic_timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
