from __future__ import annotations

from pathlib import Path

import httpx
import sqlalchemy as sa

from src.infrastructure.identity.keycloak_admin import (
    KeycloakAdminConfig,
    KeycloakAdminIdentityProvider,
)
from src.infrastructure.persistence.database import create_engine, create_session_factory
from src.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from src.infrastructure.security.jwks import JwksCache
from src.infrastructure.security.jwt_validator import JwtTokenValidator
from src.infrastructure.seed_data import load_role_policy
from src.infrastructure.settings import Settings
from src.interfaces.api.dependencies import Container


def build_container(settings: Settings) -> Container:
    # Fail fast at startup if the policy file is missing or malformed.
    policy = {role.name: role for role in load_role_policy(Path(settings.policy_file)).roles}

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
    identity = KeycloakAdminIdentityProvider(
        KeycloakAdminConfig(
            base_url=settings.keycloak_base_url,
            realm=settings.keycloak_realm,
            client_id=settings.keycloak_admin_client_id,
            client_secret=settings.keycloak_admin_client_secret.get_secret_value(),
        ),
        http_client,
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
        identity=identity,
        policy=policy,
        internal_api_key=settings.internal_api_key.get_secret_value(),
    )
