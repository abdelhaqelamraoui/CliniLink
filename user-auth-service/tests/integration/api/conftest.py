from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

import httpx
import pytest
import pytest_asyncio

from src.application.ports import UnitOfWork
from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container
from tests.fakes.auth import FakeTokenValidator

FIXED_NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


@pytest.fixture
def validator() -> FakeTokenValidator:
    return FakeTokenValidator()


async def _database_ok() -> None:
    return None


@pytest_asyncio.fixture
async def client(
    new_uow: Callable[[], UnitOfWork], validator: FakeTokenValidator
) -> AsyncIterator[httpx.AsyncClient]:
    container = Container(
        uow_factory=new_uow,
        token_validator=validator,
        check_database=_database_ok,
        clock=lambda: FIXED_NOW,
    )
    app = create_app(container)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
