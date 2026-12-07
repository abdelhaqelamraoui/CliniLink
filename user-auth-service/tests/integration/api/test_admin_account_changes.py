from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.admin_account_changes import apply_deactivation, change_account_role
from src.application.ports import UnitOfWork
from src.domain.errors import IdentityProviderUnavailableError
from src.domain.value_objects import AccountStatus, Actor, AssignmentTarget, RoleName, TargetKind
from tests.fakes.auth import FakeTokenValidator, principal
from tests.fakes.identity import FakeIdentityProvider
from tests.fakes.uow import CommitFails
from tests.integration.api.conftest import FIXED_NOW
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

ADMIN_ID = UUID("ad000000-0000-4000-8000-000000000001")
SUPER_ID = UUID("5a000000-0000-4000-8000-000000000002")
SUPER2_ID = UUID("5a000000-0000-4000-8000-000000000003")
DOCTOR_ID = UUID("d0000000-0000-4000-8000-000000000004")
STAFF_ID = UUID("57000000-0000-4000-8000-000000000005")
PATIENT_ID = UUID("ca000000-0000-4000-8000-000000000006")
URL = "/api/v1/admin/users"

ACCOUNTS = [
    (ADMIN_ID, "admin@clinilink.test", RoleName.ADMIN, "tok-admin"),
    (SUPER_ID, "super@clinilink.test", RoleName.SUPER_ADMIN, "tok-super"),
    (SUPER2_ID, "super2@clinilink.test", RoleName.SUPER_ADMIN, "tok-super2"),
    (DOCTOR_ID, "doctor@clinilink.test", RoleName.DOCTOR, "tok-doctor"),
    (STAFF_ID, "staff@clinilink.test", RoleName.STAFF, "tok-staff"),
    (PATIENT_ID, "patient@clinilink.test", RoleName.PATIENT, "tok-patient"),
]


@pytest_asyncio.fixture
async def accounts(
    new_uow: Callable[[], UnitOfWork],
    validator: FakeTokenValidator,
    identity: FakeIdentityProvider,
) -> None:
    async with new_uow() as uow:
        for user_id, email, role, _ in ACCOUNTS:
            await uow.users.save(new_account(email=email, role=role, user_id=user_id))
        await uow.commit()
    for user_id, email, role, token in ACCOUNTS:
        validator.add(token, principal(user_id, email=email, roles=frozenset({role})))
        identity.add_user(
            user_id,
            email,
            enabled=True,
            roles={role} if role is not RoleName.PATIENT else set(),
            has_default_role=role is RoleName.PATIENT,
        )


def auth(token: str, key: UUID | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if key is not None:
        headers["Idempotency-Key"] = str(key)
    return headers


async def put_role(client: httpx.AsyncClient, token: str, user_id: UUID, role: str, **extra: Any):  # type: ignore[no-untyped-def]
    return await client.put(
        f"{URL}/{user_id}/roles", headers=auth(token), json={"role": role, **extra}
    )


async def act(  # type: ignore[no-untyped-def]
    client: httpx.AsyncClient, token: str, user_id: UUID, action: str, key: UUID | None = None
):
    return await client.post(f"{URL}/{user_id}/{action}", headers=auth(token, key or uuid4()))


async def scalar(engine: AsyncEngine, query: str) -> Any:
    async with engine.connect() as connection:
        return await connection.scalar(sa.text(query))


async def event_count(engine: AsyncEngine, event_type: str) -> int:
    return int(
        await scalar(
            engine, f"SELECT count(*) FROM outbox_events WHERE event_type = '{event_type}'"
        )
    )


async def db_role(engine: AsyncEngine, user_id: UUID) -> str:
    return str(
        await scalar(engine, f"SELECT role_name FROM user_roles WHERE user_id = '{user_id}'")
    )


async def db_status(engine: AsyncEngine, user_id: UUID) -> str:
    return str(await scalar(engine, f"SELECT status FROM users WHERE id = '{user_id}'"))


# ======================================================================= role change


@pytest.mark.usefixtures("accounts")
async def test_admin_promotes_a_patient_to_doctor_in_ms1_and_keycloak(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    response = await client.put(
        f"{URL}/{PATIENT_ID}/roles",
        headers={**auth("tok-admin"), "X-Correlation-ID": "trace-role"},
        json={"role": "DOCTOR"},
    )

    body = response.json()
    assert response.status_code == 200
    assert (body["role"], body["version"]) == ("DOCTOR", 2)
    remote = identity.users[PATIENT_ID]
    assert (remote.roles, remote.has_default_role) == ({RoleName.DOCTOR}, False)
    assert await db_role(engine, PATIENT_ID) == "DOCTOR"
    assert await event_count(engine, "UserRoleChanged") == 1
    assert (
        await scalar(
            engine,
            "SELECT details ->> 'previous_role' FROM admin_audit_log "
            "WHERE action = 'user.role_changed'",
        )
        == "PATIENT"
    )
    assert (
        await scalar(
            engine,
            "SELECT correlation_id FROM outbox_events WHERE event_type = 'UserRoleChanged'",
        )
        == "trace-role"
    )


@pytest.mark.usefixtures("accounts")
async def test_an_admin_cannot_grant_privileged_roles(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    for role in ("ADMIN", "SUPER_ADMIN", "PATIENT"):
        response = await put_role(client, "tok-admin", DOCTOR_ID, role)
        assert (response.status_code, response.json()["code"]) == (403, "ROLE_NOT_ASSIGNABLE")
    assert identity.calls == []
    assert await db_role(engine, DOCTOR_ID) == "DOCTOR"


@pytest.mark.usefixtures("accounts")
async def test_an_admin_cannot_touch_a_privileged_account(client: httpx.AsyncClient) -> None:
    response = await put_role(client, "tok-admin", SUPER_ID, "DOCTOR")
    assert (response.status_code, response.json()["code"]) == (403, "ROLE_NOT_ASSIGNABLE")


@pytest.mark.usefixtures("accounts")
async def test_nobody_can_change_their_own_role(client: httpx.AsyncClient) -> None:
    response = await put_role(client, "tok-super", SUPER_ID, "ADMIN")
    assert (response.status_code, response.json()["code"]) == (403, "ROLE_NOT_ASSIGNABLE")


@pytest.mark.usefixtures("accounts")
@pytest.mark.parametrize("token", ["tok-patient", "tok-doctor", "tok-staff"])
async def test_only_administrators_may_assign_roles(client: httpx.AsyncClient, token: str) -> None:
    response = await put_role(client, token, PATIENT_ID, "DOCTOR")
    assert (response.status_code, response.json()["code"]) == (403, "FORBIDDEN")


@pytest.mark.usefixtures("accounts")
async def test_super_admin_can_demote_another_super_admin_while_one_remains(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    response = await put_role(client, "tok-super", SUPER2_ID, "ADMIN")
    assert response.status_code == 200
    assert await db_role(engine, SUPER2_ID) == "ADMIN"


@pytest.mark.usefixtures("accounts")
async def test_two_super_admins_cannot_demote_each_other_at_the_same_time(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    first, second = await asyncio.gather(
        put_role(client, "tok-super", SUPER2_ID, "ADMIN"),
        put_role(client, "tok-super2", SUPER_ID, "ADMIN"),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    loser = first if first.status_code == 409 else second
    assert loser.json()["code"] == "LAST_SUPER_ADMIN"
    assert (
        await scalar(engine, "SELECT count(*) FROM user_roles WHERE role_name = 'SUPER_ADMIN'") == 1
    )


@pytest.mark.usefixtures("accounts")
async def test_assigning_the_current_role_is_a_noop_that_still_syncs_keycloak(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    identity.users[DOCTOR_ID].roles = {RoleName.ADMIN}  # drift in Keycloak

    response = await put_role(client, "tok-admin", DOCTOR_ID, "DOCTOR")

    assert response.status_code == 200
    assert response.json()["version"] == 1
    assert identity.users[DOCTOR_ID].roles == {RoleName.DOCTOR}  # repaired
    assert await event_count(engine, "UserRoleChanged") == 0


@pytest.mark.usefixtures("accounts")
async def test_stale_version_is_409(client: httpx.AsyncClient) -> None:
    response = await put_role(client, "tok-admin", PATIENT_ID, "DOCTOR", version=99)
    assert (response.status_code, response.json()["code"]) == (409, "VERSION_CONFLICT")


@pytest.mark.usefixtures("accounts")
async def test_deactivated_accounts_cannot_receive_roles(
    client: httpx.AsyncClient,
) -> None:
    await act(client, "tok-admin", PATIENT_ID, "deactivate")
    response = await put_role(client, "tok-admin", PATIENT_ID, "DOCTOR")
    assert (response.status_code, response.json()["code"]) == (403, "ACCOUNT_DEACTIVATED")


@pytest.mark.usefixtures("accounts")
async def test_leaving_the_staff_role_removes_the_staff_assignments(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork], engine: AsyncEngine
) -> None:
    async with new_uow() as uow:
        staff = await uow.users.get(STAFF_ID)
        assert staff is not None
        assignment = await uow.staff_assignments.get(STAFF_ID)
        assignment.replace_targets(
            [
                AssignmentTarget(TargetKind.DOCTOR, DOCTOR_ID),
                AssignmentTarget(TargetKind.FACILITY, uuid4()),
            ],
            actor=SUPER_ADMIN,
            staff=staff,
            now=LATER,
        )
        await uow.staff_assignments.save(assignment)
        await uow.commit()

    response = await put_role(client, "tok-admin", STAFF_ID, "DOCTOR")

    assert response.status_code == 200
    assert await scalar(engine, "SELECT count(*) FROM staff_assignments") == 0
    assert await event_count(engine, "UserRoleChanged") == 1
    assert await event_count(engine, "StaffUnassigned") == 2
    assert (
        await scalar(
            engine,
            "SELECT (details ->> 'staff_targets_cleared')::int FROM admin_audit_log "
            "WHERE action = 'user.role_changed'",
        )
        == 2
    )


@pytest.mark.usefixtures("accounts")
async def test_keycloak_failure_changes_nothing_in_ms1(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    identity.failures["set_single_role"] = IdentityProviderUnavailableError("down")

    response = await put_role(client, "tok-admin", PATIENT_ID, "DOCTOR")

    assert (response.status_code, response.json()["code"]) == (503, "IDENTITY_PROVIDER_UNAVAILABLE")
    assert await db_role(engine, PATIENT_ID) == "PATIENT"
    assert await event_count(engine, "UserRoleChanged") == 0
    assert (
        await scalar(
            engine, "SELECT count(*) FROM admin_audit_log WHERE action = 'user.role_changed'"
        )
        == 0
    )


@pytest.mark.usefixtures("accounts")
async def test_an_account_missing_in_keycloak_is_reported_as_503_not_404(
    client: httpx.AsyncClient, identity: FakeIdentityProvider
) -> None:
    del identity.users[PATIENT_ID]
    response = await put_role(client, "tok-admin", PATIENT_ID, "DOCTOR")
    assert (response.status_code, response.json()["code"]) == (503, "IDENTITY_PROVIDER_UNAVAILABLE")
    assert "reconciliation" in response.json()["detail"]


@pytest.mark.usefixtures("accounts")
async def test_role_endpoint_validation_and_lookup(client: httpx.AsyncClient) -> None:
    assert (await put_role(client, "tok-admin", uuid4(), "DOCTOR")).json()[
        "code"
    ] == "USER_NOT_FOUND"
    assert (await put_role(client, "tok-admin", PATIENT_ID, "ROOT")).status_code == 400
    missing = await client.put(f"{URL}/{PATIENT_ID}/roles", headers=auth("tok-admin"), json={})
    assert missing.status_code == 400
    extra = await put_role(client, "tok-admin", PATIENT_ID, "DOCTOR", email="x@y.fr")
    assert extra.status_code == 400


@pytest.mark.usefixtures("accounts")
async def test_a_commit_failure_after_keycloak_restores_the_previous_role(
    new_uow: Callable[[], UnitOfWork], identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    with pytest.raises(ConnectionError):
        await change_account_role(
            lambda: CommitFails(new_uow()),
            identity,
            actor=Actor(ADMIN_ID, RoleName.ADMIN),
            target_id=PATIENT_ID,
            new_role=RoleName.DOCTOR,
            expected_version=None,
            now=FIXED_NOW,
            correlation_id=None,
        )
    assert identity.users[PATIENT_ID].roles == {RoleName.PATIENT}  # restored
    assert await db_role(engine, PATIENT_ID) == "PATIENT"


# ======================================================================= deactivate


@pytest.mark.usefixtures("accounts")
async def test_admin_deactivates_a_doctor_everywhere(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    identity.users[DOCTOR_ID].sessions = 2

    response = await client.post(
        f"{URL}/{DOCTOR_ID}/deactivate",
        headers={**auth("tok-admin", uuid4()), "X-Correlation-ID": "trace-deact"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "DEACTIVATED"
    assert (identity.users[DOCTOR_ID].enabled, identity.users[DOCTOR_ID].sessions) == (False, 0)
    assert identity.calls == ["set_enabled", "logout_all_sessions"]
    assert await db_status(engine, DOCTOR_ID) == "DEACTIVATED"
    assert await event_count(engine, "UserDeactivated") == 1
    assert (
        await scalar(
            engine,
            "SELECT correlation_id FROM admin_audit_log WHERE action = 'user.deactivated'",
        )
        == "trace-deact"
    )


@pytest.mark.usefixtures("accounts")
async def test_deactivated_users_are_blocked_by_ms1_immediately(
    client: httpx.AsyncClient,
) -> None:
    await act(client, "tok-admin", DOCTOR_ID, "deactivate")
    response = await client.get("/api/v1/users/me", headers=auth("tok-doctor"))
    assert (response.status_code, response.json()["code"]) == (403, "ACCOUNT_DEACTIVATED")


@pytest.mark.usefixtures("accounts")
async def test_repeating_with_a_new_key_is_ok_and_repairs_keycloak(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    await act(client, "tok-admin", DOCTOR_ID, "deactivate")
    identity.users[DOCTOR_ID].enabled = True  # drift: Keycloak enabled again

    second = await act(client, "tok-admin", DOCTOR_ID, "deactivate")

    assert second.status_code == 200
    assert identity.users[DOCTOR_ID].enabled is False  # repaired
    assert await event_count(engine, "UserDeactivated") == 1  # no second event


@pytest.mark.usefixtures("accounts")
async def test_the_same_key_replays_without_repeating_the_work(
    client: httpx.AsyncClient, identity: FakeIdentityProvider
) -> None:
    key = uuid4()
    first = await act(client, "tok-admin", DOCTOR_ID, "deactivate", key)
    second = await act(client, "tok-admin", DOCTOR_ID, "deactivate", key)

    assert (first.status_code, second.status_code) == (200, 200)
    assert second.headers["idempotent-replayed"] == "true"
    assert identity.calls.count("set_enabled") == 1


@pytest.mark.usefixtures("accounts")
async def test_the_same_key_for_another_target_is_422(client: httpx.AsyncClient) -> None:
    key = uuid4()
    await act(client, "tok-admin", DOCTOR_ID, "deactivate", key)
    response = await act(client, "tok-admin", STAFF_ID, "deactivate", key)
    assert (response.status_code, response.json()["code"]) == (422, "IDEMPOTENCY_KEY_REUSED")


@pytest.mark.usefixtures("accounts")
async def test_the_idempotency_key_is_required(client: httpx.AsyncClient) -> None:
    response = await client.post(f"{URL}/{DOCTOR_ID}/deactivate", headers=auth("tok-admin"))
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")


@pytest.mark.usefixtures("accounts")
async def test_deactivation_rules(client: httpx.AsyncClient) -> None:
    own = await act(client, "tok-admin", ADMIN_ID, "deactivate")
    assert (own.status_code, own.json()["code"]) == (403, "FORBIDDEN")

    privileged = await act(client, "tok-admin", SUPER_ID, "deactivate")
    assert (privileged.status_code, privileged.json()["code"]) == (403, "FORBIDDEN")

    unknown = await act(client, "tok-admin", uuid4(), "deactivate")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "USER_NOT_FOUND")

    by_super = await act(client, "tok-super", ADMIN_ID, "deactivate")
    assert by_super.status_code == 200

    patient = await act(client, "tok-patient", DOCTOR_ID, "deactivate")
    assert (patient.status_code, patient.json()["code"]) == (403, "FORBIDDEN")


@pytest.mark.usefixtures("accounts")
async def test_two_super_admins_cannot_deactivate_each_other_at_the_same_time(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    first, second = await asyncio.gather(
        act(client, "tok-super", SUPER2_ID, "deactivate"),
        act(client, "tok-super2", SUPER_ID, "deactivate"),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    loser = first if first.status_code == 409 else second
    assert loser.json()["code"] == "LAST_SUPER_ADMIN"
    assert (
        await scalar(
            engine,
            "SELECT count(*) FROM users u JOIN user_roles r ON r.user_id = u.id "
            "WHERE r.role_name = 'SUPER_ADMIN' AND u.status = 'ACTIVE'",
        )
        == 1
    )


@pytest.mark.usefixtures("accounts")
async def test_keycloak_failure_leaves_the_account_active_and_the_key_reusable(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    key = uuid4()
    identity.failures["set_enabled"] = IdentityProviderUnavailableError("down")
    failed = await act(client, "tok-admin", DOCTOR_ID, "deactivate", key)
    assert (failed.status_code, failed.json()["code"]) == (503, "IDENTITY_PROVIDER_UNAVAILABLE")
    assert await db_status(engine, DOCTOR_ID) == "ACTIVE"
    assert await event_count(engine, "UserDeactivated") == 0

    del identity.failures["set_enabled"]
    retried = await act(client, "tok-admin", DOCTOR_ID, "deactivate", key)
    assert retried.status_code == 200
    assert await db_status(engine, DOCTOR_ID) == "DEACTIVATED"


@pytest.mark.usefixtures("accounts")
async def test_a_failed_session_logout_rolls_everything_back(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    identity.failures["logout_all_sessions"] = IdentityProviderUnavailableError("down")

    response = await act(client, "tok-admin", DOCTOR_ID, "deactivate")

    assert response.status_code == 503
    assert identity.users[DOCTOR_ID].enabled is True  # compensation re-enabled the user
    assert await db_status(engine, DOCTOR_ID) == "ACTIVE"
    assert await event_count(engine, "UserDeactivated") == 0


@pytest.mark.usefixtures("accounts")
async def test_a_commit_failure_after_keycloak_re_enables_the_user(
    new_uow: Callable[[], UnitOfWork], identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    with pytest.raises(ConnectionError):
        await apply_deactivation(
            lambda: CommitFails(new_uow()),
            identity,
            actor=Actor(ADMIN_ID, RoleName.ADMIN),
            target_id=DOCTOR_ID,
            now=FIXED_NOW,
            correlation_id=None,
        )
    assert identity.users[DOCTOR_ID].enabled is True
    assert await db_status(engine, DOCTOR_ID) == AccountStatus.ACTIVE.value


# ======================================================================= reactivate


@pytest.mark.usefixtures("accounts")
async def test_admin_reactivates_a_deactivated_doctor(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    await act(client, "tok-admin", DOCTOR_ID, "deactivate")

    response = await act(client, "tok-admin", DOCTOR_ID, "reactivate")

    assert response.status_code == 200
    assert response.json()["status"] == "ACTIVE"
    assert identity.users[DOCTOR_ID].enabled is True
    assert await event_count(engine, "UserReactivated") == 1
    assert (await client.get("/api/v1/users/me", headers=auth("tok-doctor"))).status_code == 200


@pytest.mark.usefixtures("accounts")
async def test_reactivating_an_active_account_is_a_noop_that_repairs_keycloak(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    identity.users[DOCTOR_ID].enabled = False  # drift

    response = await act(client, "tok-admin", DOCTOR_ID, "reactivate")

    assert response.status_code == 200
    assert identity.users[DOCTOR_ID].enabled is True
    assert await event_count(engine, "UserReactivated") == 0


@pytest.mark.usefixtures("accounts")
async def test_keycloak_failure_keeps_the_account_deactivated(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    await act(client, "tok-admin", DOCTOR_ID, "deactivate")
    identity.failures["set_enabled"] = IdentityProviderUnavailableError("down")

    response = await act(client, "tok-admin", DOCTOR_ID, "reactivate")

    assert response.status_code == 503
    assert await db_status(engine, DOCTOR_ID) == "DEACTIVATED"


@pytest.mark.usefixtures("accounts")
async def test_openapi_lists_the_new_operations(client: httpx.AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]
    assert set(paths[f"{URL}/{{user_id}}/roles"]) == {"put"}
    assert set(paths[f"{URL}/{{user_id}}/deactivate"]) == {"post"}
    assert set(paths[f"{URL}/{{user_id}}/reactivate"]) == {"post"}
