from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.ports import AuditEntry, UnitOfWork
from src.domain.staff_assignment import StaffAssignment
from src.domain.value_objects import AssignmentTarget, FullName, RoleName, TargetKind
from tests.integration.persistence.helpers import LATER, NOW, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]

OUTBOX_QUERY = sa.text(
    "SELECT event_type, aggregate_type, aggregate_version, correlation_id, "
    "published_at, attempts, payload ->> 'email' AS email "
    "FROM outbox_events ORDER BY aggregate_type, aggregate_version"
)


async def test_events_are_stored_with_the_business_change(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    account = new_account()
    account.update_profile(
        full_name=FullName("Alicia", "Martin"), phone=None, date_of_birth=None, now=LATER
    )
    events = account.pull_events()

    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.outbox.add(events, correlation_id="corr-1")
        await uow.commit()

    async with engine.connect() as connection:
        rows = (await connection.execute(OUTBOX_QUERY)).mappings().all()

    assert [row["event_type"] for row in rows] == ["UserAccountCreated", "UserProfileUpdated"]
    assert [row["aggregate_version"] for row in rows] == [1, 2]
    assert {row["aggregate_type"] for row in rows} == {"user"}
    assert {row["correlation_id"] for row in rows} == {"corr-1"}
    assert all(row["published_at"] is None and row["attempts"] == 0 for row in rows)
    assert rows[0]["email"] == "alice@example.com"


async def test_staff_events_use_their_own_stream(new_uow: NewUow, engine: AsyncEngine) -> None:
    staff = new_account(email="staff@example.com", role=RoleName.STAFF)
    assignment = StaffAssignment(staff_user_id=staff.id)
    assignment.replace_targets(
        [AssignmentTarget(TargetKind.DOCTOR, uuid4())], actor=SUPER_ADMIN, staff=staff, now=NOW
    )
    events = assignment.pull_events()

    async with new_uow() as uow:
        await uow.users.save(staff)
        await uow.staff_assignments.save(assignment)
        await uow.outbox.add(events, correlation_id=None)
        await uow.commit()

    async with engine.connect() as connection:
        rows = (await connection.execute(OUTBOX_QUERY)).mappings().all()
    assert [(row["event_type"], row["aggregate_type"]) for row in rows] == [
        ("StaffAssigned", "staff_assignment")
    ]
    assert rows[0]["correlation_id"] is None


async def test_business_change_and_outbox_roll_back_together(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    account = new_account()
    events = account.pull_events()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.outbox.add(events, correlation_id="corr-2")
        # no commit

    async with engine.connect() as connection:
        users = await connection.scalar(sa.text("SELECT count(*) FROM users"))
        outbox = await connection.scalar(sa.text("SELECT count(*) FROM outbox_events"))
    assert (users, outbox) == (0, 0)


async def test_adding_no_events_is_a_noop(new_uow: NewUow, engine: AsyncEngine) -> None:
    async with new_uow() as uow:
        await uow.outbox.add([], correlation_id=None)
        await uow.commit()
    async with engine.connect() as connection:
        assert await connection.scalar(sa.text("SELECT count(*) FROM outbox_events")) == 0


async def test_audit_entries_are_appended(new_uow: NewUow, engine: AsyncEngine) -> None:
    actor_id = uuid4()
    target_id = uuid4()
    async with new_uow() as uow:
        await uow.audit.append(
            AuditEntry(
                occurred_at=NOW,
                actor_id=actor_id,
                action="user.role_changed",
                target_type="user",
                target_id=target_id,
                correlation_id="corr-3",
                details={"new_role": "DOCTOR"},
            )
        )
        await uow.commit()

    async with engine.connect() as connection:
        row = (
            (
                await connection.execute(
                    sa.text(
                        "SELECT action, target_type, target_id, correlation_id, "
                        "details ->> 'new_role' AS new_role "
                        "FROM admin_audit_log WHERE actor_id = :actor"
                    ),
                    {"actor": actor_id},
                )
            )
            .mappings()
            .one()
        )
    assert row["action"] == "user.role_changed"
    assert row["target_type"] == "user"
    assert row["target_id"] == target_id
    assert row["correlation_id"] == "corr-3"
    assert row["new_role"] == "DOCTOR"


async def test_audit_entry_is_discarded_when_the_transaction_rolls_back(
    new_uow: NewUow, engine: AsyncEngine
) -> None:
    actor_id = uuid4()
    async with new_uow() as uow:
        await uow.audit.append(AuditEntry(occurred_at=NOW, actor_id=actor_id, action="x.y"))
        await uow.rollback()
    async with engine.connect() as connection:
        count = await connection.scalar(
            sa.text("SELECT count(*) FROM admin_audit_log WHERE actor_id = :actor"),
            {"actor": actor_id},
        )
    assert count == 0
