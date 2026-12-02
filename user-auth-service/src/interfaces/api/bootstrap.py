"""Builds the production Container from environment settings (used by the app lifespan)."""

from __future__ import annotations

import httpx
import sqlalchemy as sa

from src.infrastructure.persistence.database import create_engine, create_session_factory
from src.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from src.infrastructure.security.jwks import JwksCache
from src.infrastructure.security.jwt_validator import JwtTokenValidator
from src.infrastructure.settings import Settings
from src.interfaces.api.dependencies import Container


def build_container(settings: Settings) -> Container:
    engine = create_engine(settings.ms1_database_url)
    session_factory = create_session_factory(engine)
    http_client = httpx.AsyncClient()
    jwks = JwksCache(
        settings.keycloak_jwks_url,
        http_client,
        ttl_seconds=settings.jwks_cache_ttl_seconds,
        min_refresh_interval_seconds=settings.jwks_min_refresh_interval_seconds,
        timeout=settings.http_timeout_seconds,
    )
    validator = JwtTokenValidator(
        jwks,
        issuer=settings.keycloak_issuer,
        audience=settings.jwt_audience,
        leeway_seconds=settings.jwt_leeway_seconds,
    )

    async def check_database() -> None:
        async with engine.connect() as connection:
            await connection.execute(sa.text("SELECT 1"))

    async def close() -> None:
        await http_client.aclose()
        await engine.dispose()

    return Container(
        uow_factory=lambda: SqlAlchemyUnitOfWork(session_factory),
        token_validator=validator,
        check_database=check_database,
        close=close,
    )
