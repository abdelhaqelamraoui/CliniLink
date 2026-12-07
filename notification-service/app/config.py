from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "notification-service"

    # Notification DB (PostgreSQL)
    database_url: str = "postgresql+asyncpg://notification:notification@localhost:5432/notification_db"

    # Message broker (RabbitMQ)
    rabbitmq_url: str = "amqp://clinilink:clinilink@localhost:5672/clinilink"
    events_exchange: str = "clinilink.events"          # topic exchange shared by all services
    dead_letter_exchange: str = "clinilink.dlx"
    queue_name: str = "notification-service"
    appointment_routing_key: str = "appointment.event"
    doctor_absence_routing_key: str = "doctor.absence.recorded"
    consumer_enabled: bool = True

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
