
from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from src.application.ports import UnitOfWork
from src.infrastructure.seed_data import load_role_policy
from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container
from tests.fakes.auth import FakeTokenValidator
from tests.fakes.identity import FakeIdentityProvider

FIXED_NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
TEST_INTERNAL_KEY = "test-only-internal-api-key-0123456789"

POLICY_FILE = (
    Path(__file__).resolve().parents[4]
    / "shared"
    / "policy"
    / "role-permissions.yaml"
)


@pytest.fixture
def validator() -> FakeTokenValidator:
    return FakeTokenValidator()


@pytest.fixture
def identity() -> FakeIdentityProvider:
    return FakeIdentityProvider()


async def _database_ok() -> None:
    return None


@pytest_asyncio.fixture
async def client(
    new_uow: Callable[[], UnitOfWork],
    validator: FakeTokenValidator,
    identity: FakeIdentityProvider,
) -> AsyncIterator[httpx.AsyncClient]:
    container = Container(
        uow_factory=new_uow,
        token_validator=validator,
        check_database=_database_ok,
        clock=lambda: FIXED_NOW,
        identity=identity,
        policy={role.name: role for role in load_role_policy(POLICY_FILE).roles},
        internal_api_key=TEST_INTERNAL_KEY,
    )

    app = create_app(container)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as http_client:
        yield http_client
