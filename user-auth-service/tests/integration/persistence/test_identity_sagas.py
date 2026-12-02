from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.identity import IdentityProvider
from src.application.identity_sagas import create_privileged_account
from src.application.ports import UnitOfWork
from src.domain.errors import (
    EmailAlreadyRegisteredError,
    IdentityProviderUnavailableError,
    RoleNotAssignableError,
)
from src.domain.value_objects import AccountStatus, Actor, Email, FullName, RoleName
from tests.fakes.identity import FakeIdentityProvider
from tests.integration.persistence.helpers import NOW, SUPER_ADMIN, new_account
from src.application.identity_sagas import (
    CreatePrivilegedAccountResult,
    create_privileged_account,
)

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]
ADMIN = Actor(user_id=UUID(int=4242), role=RoleName.ADMIN)
EMAIL = Email("new.doctor@clinilink.test")
NAME = FullName("New", "Doctor")


async def run(
    new_uow: NewUow,
    fake: FakeIdentityProvider,
    *,
    actor: Actor = ADMIN,
    role: RoleName = RoleName.DOCTOR,
    email: Email = EMAIL,
) -> CreatePrivilegedAccountResult: 
    identity: IdentityProvider = fake
    return await create_privileged_account(
        new_uow,
        identity,
        actor=actor,
        email=email,
        full_name=NAME,
        role=role,
        now=NOW,
        correlation_id="corr-1",
    )


async def count(engine: AsyncEngine, table: str) -> int:
    async with engine.connect() as connection:
        value = await connection.scalar(sa.text(f"SELECT count(*) FROM {table}"))
    return int(value or 0)


async def test_admin_creates_a_doctor_everywhere(new_uow: NewUow, engine: AsyncEngine) -> None:
    fake = FakeIdentityProvider()

    result = await run(new_uow, fake)

    assert result.setup_email_sent is True
    assert fake.calls == [
        "create_user",
        "set_single_role",
        "set_enabled",
        "send_account_setup_email",
    ]
    remote = fake.users[result.user_id]
    assert remote.enabled is True
    assert remote.roles == {RoleName.DOCTOR}
    assert remote.has_default_role is False  # decision 2: exactly one role

    async with new_uow() as uow:
        account = await uow.users.get(result.user_id)
    assert account is not None
    assert (account.role, account.status) == (RoleName.DOCTOR, AccountStatus.ACTIVE)

    async with engine.connect() as connection:
        event = (
            await connection.execute(
                sa.text(
                    "SELECT event_type, correlation_id, payload ->> 'created_by' AS created_by "
                    "FROM outbox_events"
                )
            )
        ).one()
        audit = await connection.scalar(
            sa.text("SELECT action FROM admin_audit_log WHERE target_id = :id"),
            {"id": result.user_id},
        )
    assert (event.event_type, event.correlation_id) == ("UserAccountCreated", "corr-1")
    assert event.created_by == str(ADMIN.user_id)
    assert audit == "user.created"


async def test_admin_cannot_create_privileged_roles_and_keycloak_is_not_touched(
    new_uow: NewUow,
) -> None:
    fake = FakeIdentityProvider()
    with pytest.raises(RoleNotAssignableError):
        await run(new_uow, fake, role=RoleName.ADMIN)
    assert fake.calls == []


async def test_super_admin_can_create_an_admin(new_uow: NewUow) -> None:
    fake = FakeIdentityProvider()
    result = await run(new_uow, fake, actor=SUPER_ADMIN, role=RoleName.ADMIN)
    assert fake.users[result.user_id].roles == {RoleName.ADMIN}


async def test_existing_ms1_email_is_rejected_before_keycloak(new_uow: NewUow) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email=EMAIL.value))
        await uow.commit()
    fake = FakeIdentityProvider()
    with pytest.raises(EmailAlreadyRegisteredError):
        await run(new_uow, fake)
    assert fake.calls == []


async def test_existing_keycloak_email_is_reported_and_nothing_is_stored(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    fake = FakeIdentityProvider()
    fake.add_user(uuid4(), EMAIL.value)
    with pytest.raises(EmailAlreadyRegisteredError):
        await run(new_uow, fake)
    assert fake.calls == ["create_user"]
    assert await count(engine, "users") == 0


@pytest.mark.parametrize("failing_step", ["set_single_role", "set_enabled"])
async def test_keycloak_failure_deletes_the_created_identity(
    new_uow: NewUow, engine: AsyncEngine, failing_step: str
) -> None:
    fake = FakeIdentityProvider()
    fake.failures[failing_step] = IdentityProviderUnavailableError("down")
    with pytest.raises(IdentityProviderUnavailableError):
        await run(new_uow, fake)
    assert "delete_user" in fake.calls
    assert fake.users == {}
    assert await count(engine, "users") == 0
    assert await count(engine, "outbox_events") == 0


async def test_database_failure_after_keycloak_deletes_the_created_identity(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    fake = FakeIdentityProvider()

    async def concurrent_registration() -> None:
        # Somebody else takes the email between our pre-check and our commit.
        async with new_uow() as uow:
            await uow.users.save(new_account(email=EMAIL.value))
            await uow.commit()

    fake.hooks["set_single_role"] = concurrent_registration

    with pytest.raises(EmailAlreadyRegisteredError):
        await run(new_uow, fake)

    assert fake.users == {}  # compensation removed our Keycloak user
    assert await count(engine, "users") == 1  # only the concurrent registration remains
    assert await count(engine, "outbox_events") == 0


async def test_failed_compensation_does_not_hide_the_original_error(new_uow: NewUow) -> None:
    fake = FakeIdentityProvider()
    fake.failures["set_enabled"] = IdentityProviderUnavailableError("enable failed")
    fake.failures["delete_user"] = IdentityProviderUnavailableError("delete failed")
    with pytest.raises(IdentityProviderUnavailableError, match="enable failed"):
        await run(new_uow, fake)


async def test_setup_email_failure_keeps_the_account(new_uow: NewUow) -> None:
    fake = FakeIdentityProvider()
    fake.failures["send_account_setup_email"] = IdentityProviderUnavailableError("smtp down")

    result = await run(new_uow, fake)

    assert result.setup_email_sent is False
    async with new_uow() as uow:
        assert await uow.users.get(result.user_id) is not None
    assert result.user_id in fake.users
