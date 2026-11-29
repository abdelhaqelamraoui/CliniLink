from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

pytestmark = pytest.mark.integration

DBError = sa.exc.DBAPIError  # IntegrityError and driver errors are all DBAPIError subclasses


async def insert_user(
    connection: AsyncConnection,
    *,
    email: str = "alice@example.com",
    status: str = "ACTIVE",
    user_id: UUID | None = None,
) -> UUID:
    new_id = user_id or uuid4()
    await connection.execute(
        sa.text(
            "INSERT INTO users (id, email, first_name, last_name, status, version, "
            "created_at, updated_at) "
            "VALUES (:id, :email, 'Alice', 'Martin', :status, 1, now(), now())"
        ),
        {"id": new_id, "email": email, "status": status},
    )
    return new_id


async def insert_audit_row(connection: AsyncConnection) -> None:
    await connection.execute(
        sa.text(
            "INSERT INTO admin_audit_log (occurred_at, actor_id, action) "
            "VALUES (now(), :actor, 'user.deactivate')"
        ),
        {"actor": uuid4()},
    )


async def test_email_must_be_lowercase(engine: AsyncEngine) -> None:
    with pytest.raises(DBError, match="ck_users_email_lowercase"):
        async with engine.begin() as connection:
            await insert_user(connection, email="Alice@Example.com")


async def test_email_must_be_unique(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await insert_user(connection)
    with pytest.raises(DBError, match="uq_users_email"):
        async with engine.begin() as connection:
            await insert_user(connection)


async def test_user_status_is_restricted(engine: AsyncEngine) -> None:
    with pytest.raises(DBError, match="ck_users_status"):
        async with engine.begin() as connection:
            await insert_user(connection, status="BANNED")


async def test_staff_assignment_target_kind_is_restricted(engine: AsyncEngine) -> None:
    with pytest.raises(DBError, match="ck_staff_assignments_target_kind"):
        async with engine.begin() as connection:
            user_id = await insert_user(connection)
            await connection.execute(
                sa.text(
                    "INSERT INTO staff_assignment_sets (staff_user_id, version, updated_at) "
                    "VALUES (:id, 0, now())"
                ),
                {"id": user_id},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO staff_assignments "
                    "(staff_user_id, target_kind, target_id, assigned_at) "
                    "VALUES (:id, 'CLINIC', :target, now())"
                ),
                {"id": user_id, "target": uuid4()},
            )


async def test_user_roles_require_an_existing_role(engine: AsyncEngine) -> None:
    with pytest.raises(DBError, match="fk_user_roles_role_name"):
        async with engine.begin() as connection:
            user_id = await insert_user(connection)
            await connection.execute(
                sa.text(
                    "INSERT INTO user_roles (user_id, role_name, assigned_at) "
                    "VALUES (:id, 'PATIENT', now())"
                ),
                {"id": user_id},
            )


async def test_outbox_stream_versions_are_unique_per_aggregate_type(engine: AsyncEngine) -> None:
    aggregate_id = uuid4()
    insert = sa.text(
        "INSERT INTO outbox_events (id, aggregate_type, aggregate_id, aggregate_version, "
        "event_type, payload, occurred_at) "
        "VALUES (:id, :kind, :aggregate, 1, 'UserAccountCreated', CAST(:payload AS jsonb), now())"
    )

    def params(kind: str) -> dict[str, object]:
        return {
            "id": uuid4(),
            "kind": kind,
            "aggregate": aggregate_id,
            "payload": json.dumps({"k": "v"}),
        }

    async with engine.begin() as connection:
        await connection.execute(insert, params("user"))
        # Same aggregate id and version, different stream: allowed.
        await connection.execute(insert, params("staff_assignment"))

    with pytest.raises(DBError, match="uq_outbox_events_aggregate_stream"):
        async with engine.begin() as connection:
            await connection.execute(insert, params("user"))


async def test_audit_log_accepts_inserts(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await insert_audit_row(connection)
        count = await connection.scalar(sa.text("SELECT count(*) FROM admin_audit_log"))
    assert count is not None
    assert count >= 1


async def test_audit_log_rejects_update(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await insert_audit_row(connection)
    with pytest.raises(DBError, match="append-only"):
        async with engine.begin() as connection:
            await connection.execute(sa.text("UPDATE admin_audit_log SET action = 'tampered'"))


async def test_audit_log_rejects_delete(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await insert_audit_row(connection)
    with pytest.raises(DBError, match="append-only"):
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM admin_audit_log"))


async def test_audit_log_rejects_truncate_even_in_purge_mode(engine: AsyncEngine) -> None:
    with pytest.raises(DBError, match="append-only"):
        async with engine.begin() as connection:
            await connection.execute(sa.text("SET LOCAL clinilink.audit_purge = 'on'"))
            await connection.execute(sa.text("TRUNCATE admin_audit_log"))


async def test_audit_log_allows_delete_only_in_purge_mode(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await insert_audit_row(connection)
    async with engine.begin() as connection:
        await connection.execute(sa.text("SET LOCAL clinilink.audit_purge = 'on'"))
        result = await connection.execute(sa.text("DELETE FROM admin_audit_log"))
    assert result.rowcount >= 1
