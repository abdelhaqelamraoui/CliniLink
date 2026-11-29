from __future__ import annotations

import asyncio
import os
from typing import Any

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from src.infrastructure.persistence.models import Base
from tests.integration.conftest import make_alembic_config

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "admin_audit_log",
    "alembic_version",
    "idempotency_keys",
    "outbox_events",
    "permissions",
    "processed_events",
    "role_permissions",
    "roles",
    "staff_assignment_sets",
    "staff_assignments",
    "user_roles",
    "users",
}


async def _table_names(url: str) -> set[str]:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            names = await connection.run_sync(lambda sync: sa.inspect(sync).get_table_names())
            return set(names)
    finally:
        await engine.dispose()


async def test_all_expected_tables_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        names = await connection.run_sync(lambda sync: sa.inspect(sync).get_table_names())
    assert set(names) == EXPECTED_TABLES


async def test_migrated_schema_matches_the_models(engine: AsyncEngine) -> None:
    def diff(sync_connection: Connection) -> list[Any]:
        context = MigrationContext.configure(sync_connection, opts={"compare_type": True})
        return list(compare_metadata(context, Base.metadata))

    async with engine.connect() as connection:
        assert await connection.run_sync(diff) == []


def test_downgrade_to_base_then_upgrade_again(migrated_database: str) -> None:
    os.environ["MS1_DATABASE_URL"] = migrated_database
    config = make_alembic_config()
    command.downgrade(config, "base")
    try:
        assert asyncio.run(_table_names(migrated_database)) == {"alembic_version"}
    finally:
        command.upgrade(config, "head")
    assert asyncio.run(_table_names(migrated_database)) == EXPECTED_TABLES
