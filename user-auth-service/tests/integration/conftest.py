"""Integration fixtures: a real PostgreSQL (Testcontainers) with the Alembic schema applied.

Set TEST_DATABASE_URL (postgresql+asyncpg://...) to use an existing database instead of
starting a container. Test-container credentials below are throw-away and DEV/TEST ONLY.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from src.application.ports import UnitOfWork
from src.domain.value_objects import RoleName
from src.infrastructure.persistence.database import create_session_factory
from src.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork

POSTGRES_IMAGE = "postgres:17.2-bookworm"
SERVICE_ROOT = Path(__file__).resolve().parents[2]

# Tables the tests may wipe. admin_audit_log is append-only and roles/permissions are seed data.
MUTABLE_TABLES = (
    "staff_assignments, staff_assignment_sets, user_roles, users, "
    "outbox_events, processed_events, idempotency_keys"
)


def make_alembic_config() -> Config:
    config = Config(str(SERVICE_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(SERVICE_ROOT / "migrations"))
    return config


async def _ping(url: str) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.execute(sa.text("SELECT 1"))
    finally:
        await engine.dispose()


def _wait_until_ready(url: str, timeout_seconds: float = 60.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            asyncio.run(_ping(url))
            return
        except Exception:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    external = os.environ.get("TEST_DATABASE_URL")
    if external:
        _wait_until_ready(external)
        yield external
        return

    from testcontainers.core.container import DockerContainer

    container = (
        DockerContainer(POSTGRES_IMAGE)
        .with_env("POSTGRES_USER", "test")
        .with_env("POSTGRES_PASSWORD", "test-only")  # throw-away container
        .with_env("POSTGRES_DB", "test")
        .with_exposed_ports(5432)
    )
    with container:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(5432)
        url = f"postgresql+asyncpg://test:test-only@{host}:{port}/test"
        _wait_until_ready(url)
        yield url


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    os.environ["MS1_DATABASE_URL"] = database_url
    command.upgrade(make_alembic_config(), "head")
    return database_url


@pytest_asyncio.fixture
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        migrated_database, poolclass=NullPool, connect_args={"timeout": 15}
    )
    try:
        for attempt in range(3):
            try:
                async with engine.begin() as connection:
                    await connection.execute(
                        sa.text(f"TRUNCATE {MUTABLE_TABLES} RESTART IDENTITY CASCADE")
                    )
                    # admin_audit_log is append-only: only this controlled purge mode may clear it.
                    await connection.execute(sa.text("SET LOCAL clinilink.audit_purge = 'on'"))
                    await connection.execute(sa.text("DELETE FROM admin_audit_log"))
                break
            except (TimeoutError, OSError):
                if attempt == 2:
                    raise
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def seeded_roles(engine: AsyncEngine) -> None:
    """Phase 2d seeds roles for real; tests that store accounts insert them themselves."""
    async with engine.begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO roles (name, description) VALUES (:name, :description) "
                "ON CONFLICT (name) DO NOTHING"
            ),
            [{"name": role.value, "description": f"{role.value} role"} for role in RoleName],
        )


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)


@pytest.fixture
def new_uow(
    session_factory: async_sessionmaker[AsyncSession], seeded_roles: None
) -> Callable[[], UnitOfWork]:
    def factory() -> UnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    return factory
