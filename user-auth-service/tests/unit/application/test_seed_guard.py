from __future__ import annotations

from datetime import UTC, datetime

import pytest

from src.application.ports import UnitOfWork
from src.application.seeding import DevSeedData, SeedRefused, seed_dev_accounts


def unreachable_factory() -> UnitOfWork:
    raise AssertionError("a unit of work must not be opened when seeding is refused")


@pytest.mark.parametrize("app_env", [None, "", "prod", "production", "staging", "DEV", " dev"])
async def test_seed_dev_refuses_outside_the_dev_environment(app_env: str | None) -> None:
    with pytest.raises(SeedRefused):
        await seed_dev_accounts(
            unreachable_factory,
            app_env=app_env,
            data=DevSeedData(accounts=(), staff_assignments=()),
            now=datetime(2026, 11, 29, tzinfo=UTC),
        )
