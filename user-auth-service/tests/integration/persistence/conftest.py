from __future__ import annotations

from collections.abc import Callable

import pytest
import pytest_asyncio
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.application.ports import UnitOfWork
from src.domain.value_objects import RoleName
from src.infrastructure.persistence.database import create_session_factory
from src.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork


@pytest_asyncio.fixture(autouse=True)
async def seeded_roles(engine: AsyncEngine) -> None:
    """Phase 2d seeds roles for real; until then the tests insert them."""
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
def new_uow(session_factory: async_sessionmaker[AsyncSession]) -> Callable[[], UnitOfWork]:
    def factory() -> UnitOfWork:
        return SqlAlchemyUnitOfWork(session_factory)

    return factory
