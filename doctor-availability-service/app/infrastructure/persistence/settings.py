from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    db_user: str = Field(validation_alias=AliasChoices("DOCTOR_DB_USER", "DB_USERNAME"))
    db_password: str = Field(
        validation_alias=AliasChoices("DOCTOR_DB_PASSWORD", "DB_PASSWORD")
    )
    db_name: str = Field(validation_alias=AliasChoices("DOCTOR_DB_NAME", "DB_DATABASE"))
    db_host: str = Field(
        default="localhost",
        validation_alias=AliasChoices("DOCTOR_DB_HOST", "DB_HOST"),
    )
    db_port: int = Field(
        default=5434,
        validation_alias=AliasChoices("DOCTOR_DB_PORT", "DB_PORT"),
    )

    rabbitmq_url: str = Field(
        default="amqp://guest:guest@localhost:5672/%2F",
        validation_alias="RABBITMQ_URL",
    )
    rabbitmq_exchange: str = Field(
        default="clinilink.events",
        validation_alias="RABBITMQ_EXCHANGE",
    )

    ms6_doctor_ratings_url_template: str | None = Field(
        default=None,
        validation_alias="MS6_DOCTOR_RATINGS_URL_TEMPLATE",
    )

    ms6_timeout_seconds: float = Field(
        default=3.0,
        gt=0,
        validation_alias="MS6_TIMEOUT_SECONDS",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
