from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.ports import UnitOfWork
from src.application.seeding import sync_role_policy
from src.domain.role import Role
from src.domain.value_objects import RoleName
from src.infrastructure.seed_data import load_role_policy

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]

POLICY_FILE = Path(__file__).resolve().parents[4] / "shared" / "policy" / "role-permissions.yaml"


def as_codes(roles: Sequence[Role]) -> dict[RoleName, set[str]]:
    return {role.name: {p.code for p in role.permissions} for role in roles}


async def test_sync_stores_the_whole_policy(new_uow: NewUow) -> None:
    policy = load_role_policy(POLICY_FILE)
    await sync_role_policy(new_uow, policy.roles)

    async with new_uow() as uow:
        stored = await uow.roles.list_all()

    assert as_codes(stored) == as_codes(policy.roles)
    assert {role.name: role.description for role in stored} == {
        role.name: role.description for role in policy.roles
    }


async def test_sync_is_idempotent(new_uow: NewUow, engine: AsyncEngine) -> None:
    policy = load_role_policy(POLICY_FILE)
    await sync_role_policy(new_uow, policy.roles)
    await sync_role_policy(new_uow, policy.roles)

    async with engine.connect() as connection:
        links = await connection.scalar(sa.text("SELECT count(*) FROM role_permissions"))
        permissions = await connection.scalar(sa.text("SELECT count(*) FROM permissions"))
    assert links == 2 + 2 + 2 + 9 + 10
    assert permissions == 10


async def test_permissions_removed_from_the_policy_are_removed_from_the_database(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    policy = load_role_policy(POLICY_FILE)
    await sync_role_policy(new_uow, policy.roles)

    reduced = [
        replace(
            role,
            permissions=frozenset(p for p in role.permissions if p.code != "dlq:replay"),
        )
        for role in policy.roles
    ]
    await sync_role_policy(new_uow, reduced)

    async with new_uow() as uow:
        stored = await uow.roles.list_all()
    assert all("dlq:replay" not in codes for codes in as_codes(stored).values())
    async with engine.connect() as connection:
        remaining = await connection.scalar(
            sa.text("SELECT count(*) FROM permissions WHERE code = 'dlq:replay'")
        )
    assert remaining == 0


async def test_role_descriptions_are_updated(new_uow: NewUow) -> None:
    policy = load_role_policy(POLICY_FILE)
    await sync_role_policy(new_uow, policy.roles)
    changed = [
        replace(role, description="Renamed") if role.name is RoleName.STAFF else role
        for role in policy.roles
    ]
    await sync_role_policy(new_uow, changed)

    async with new_uow() as uow:
        stored = {role.name: role for role in await uow.roles.list_all()}
    assert stored[RoleName.STAFF].description == "Renamed"
    assert stored[RoleName.ADMIN].description == next(
        role.description for role in policy.roles if role.name is RoleName.ADMIN
    )
