from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.ports import UnitOfWork
from src.application.seeding import (
    SYSTEM_ACTOR,
    BootstrapRefused,
    SeedConflict,
    SeedRefused,
    bootstrap_super_admin,
    seed_dev_accounts,
)
from src.domain.errors import EmailAlreadyRegisteredError, ProfileAlreadyExistsError
from src.domain.value_objects import Email, FullName, RoleName
from src.infrastructure.seed_data import load_dev_accounts
from tests.integration.persistence.helpers import NOW, new_account

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]

DEV_ACCOUNTS_FILE = Path(__file__).resolve().parents[4] / "shared" / "dev" / "dev-accounts.json"
SUB = UUID("11111111-2222-4333-8444-555555555555")

ROLES_QUERY = sa.text(
    "SELECT u.email, ur.role_name FROM users u JOIN user_roles ur ON ur.user_id = u.id "
    "ORDER BY u.email"
)
EVENTS_QUERY = sa.text(
    "SELECT event_type, count(*) AS n FROM outbox_events GROUP BY event_type ORDER BY event_type"
)


async def test_seed_dev_creates_accounts_assignment_events_and_audit(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    data = load_dev_accounts(DEV_ACCOUNTS_FILE)

    report = await seed_dev_accounts(new_uow, app_env="dev", data=data, now=NOW)

    assert report.created == ("patient", "doctor", "staff", "admin", "superadmin")
    assert report.skipped == ()
    assert report.assignments_created == 1

    async with engine.connect() as connection:
        roles = {row.email: row.role_name for row in await connection.execute(ROLES_QUERY)}
        events = {row.event_type: row.n for row in await connection.execute(EVENTS_QUERY)}
        audit = await connection.scalar(
            sa.text("SELECT count(*) FROM admin_audit_log WHERE action LIKE 'dev.seed.%'")
        )
        assigned = await connection.scalar(sa.text("SELECT count(*) FROM staff_assignments"))
    assert roles == {
        "admin@clinilink.test": "ADMIN",
        "doctor@clinilink.test": "DOCTOR",
        "patient@clinilink.test": "PATIENT",
        "staff@clinilink.test": "STAFF",
        "superadmin@clinilink.test": "SUPER_ADMIN",
    }
    assert events == {"StaffAssigned": 1, "UserAccountCreated": 5}
    assert audit == 6
    assert assigned == 1


async def test_seed_dev_is_idempotent(new_uow: NewUow, engine: AsyncEngine) -> None:
    data = load_dev_accounts(DEV_ACCOUNTS_FILE)
    await seed_dev_accounts(new_uow, app_env="dev", data=data, now=NOW)

    second = await seed_dev_accounts(new_uow, app_env="dev", data=data, now=NOW)

    assert second.created == ()
    assert second.skipped == ("patient", "doctor", "staff", "admin", "superadmin")
    assert second.assignments_created == 0
    async with engine.connect() as connection:
        outbox = await connection.scalar(sa.text("SELECT count(*) FROM outbox_events"))
    assert outbox == 6


async def test_seed_dev_refuses_outside_dev_without_touching_the_database(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    data = load_dev_accounts(DEV_ACCOUNTS_FILE)
    with pytest.raises(SeedRefused):
        await seed_dev_accounts(new_uow, app_env="prod", data=data, now=NOW)
    async with engine.connect() as connection:
        assert await connection.scalar(sa.text("SELECT count(*) FROM users")) == 0


async def test_seed_dev_reports_an_email_owned_by_another_account(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email="patient@clinilink.test"))
        await uow.commit()
    with pytest.raises(SeedConflict):
        await seed_dev_accounts(
            new_uow, app_env="dev", data=load_dev_accounts(DEV_ACCOUNTS_FILE), now=NOW
        )


async def test_bootstrap_creates_the_first_super_admin(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    created = await bootstrap_super_admin(
        new_uow,
        user_id=SUB,
        email=Email("Owner@Example.com"),
        full_name=FullName("Super", "Administrator"),
        now=NOW,
    )

    assert created == SUB
    async with new_uow() as uow:
        account = await uow.users.get(SUB)
    assert account is not None
    assert account.role is RoleName.SUPER_ADMIN
    assert account.email.value == "owner@example.com"

    async with engine.connect() as connection:
        event = (
            await connection.execute(
                sa.text(
                    "SELECT event_type, payload ->> 'created_by' AS created_by FROM outbox_events"
                )
            )
        ).one()
        audit = (
            await connection.execute(
                sa.text(
                    "SELECT action, details::text AS details FROM admin_audit_log "
                    "WHERE action = 'bootstrap.super_admin_created'"
                )
            )
        ).one()
    assert event.event_type == "UserAccountCreated"
    assert event.created_by == str(SYSTEM_ACTOR.user_id)
    assert "owner@example.com" not in audit.details  # no personal data in the audit log


async def test_bootstrap_refuses_when_a_super_admin_exists(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email="boss@example.com", role=RoleName.SUPER_ADMIN))
        await uow.commit()
    with pytest.raises(BootstrapRefused):
        await bootstrap_super_admin(
            new_uow,
            user_id=SUB,
            email=Email("owner@example.com"),
            full_name=FullName("Super", "Administrator"),
            now=NOW,
        )


async def test_bootstrap_reports_a_taken_email(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email="owner@example.com"))
        await uow.commit()
    with pytest.raises(EmailAlreadyRegisteredError):
        await bootstrap_super_admin(
            new_uow,
            user_id=SUB,
            email=Email("owner@example.com"),
            full_name=FullName("Super", "Administrator"),
            now=NOW,
        )


async def test_bootstrap_reports_an_existing_sub(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email="someone@example.com", user_id=SUB))
        await uow.commit()
    with pytest.raises(ProfileAlreadyExistsError):
        await bootstrap_super_admin(
            new_uow,
            user_id=SUB,
            email=Email("owner@example.com"),
            full_name=FullName("Super", "Administrator"),
            now=NOW,
        )
