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

from src.application.ports import UnitOfWork
from src.domain.value_objects import RoleName
from tests.fakes.auth import FakeTokenValidator, principal
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

ADMIN_ID = UUID("ad000000-0000-4000-8000-000000000001")
SUPER_ID = UUID("5a000000-0000-4000-8000-000000000002")
STAFF_ID = UUID("57000000-0000-4000-8000-000000000003")
DOCTOR_ID = UUID("d0000000-0000-4000-8000-000000000004")
PATIENT_ID = UUID("ca000000-0000-4000-8000-000000000005")
DOC_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
DOC_B = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2")
FAC_A = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1")

ACCOUNTS = [
    (ADMIN_ID, "admin@clinilink.test", RoleName.ADMIN, "tok-admin"),
    (SUPER_ID, "super@clinilink.test", RoleName.SUPER_ADMIN, "tok-super"),
    (STAFF_ID, "staff@clinilink.test", RoleName.STAFF, "tok-staff"),
    (DOCTOR_ID, "doctor@clinilink.test", RoleName.DOCTOR, "tok-doctor"),
    (PATIENT_ID, "patient@clinilink.test", RoleName.PATIENT, "tok-patient"),
]


@pytest_asyncio.fixture
async def accounts(new_uow: Callable[[], UnitOfWork], validator: FakeTokenValidator) -> None:
    async with new_uow() as uow:
        for user_id, email, role, _ in ACCOUNTS:
            await uow.users.save(new_account(email=email, role=role, user_id=user_id))
        await uow.commit()
    for user_id, email, role, token in ACCOUNTS:
        validator.add(token, principal(user_id, email=email, roles=frozenset({role})))


def url(staff_id: UUID = STAFF_ID) -> str:
    return f"/api/v1/admin/staff/{staff_id}/assignments"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def ref(kind: str, target_id: UUID) -> dict[str, str]:
    return {"kind": kind, "id": str(target_id)}


async def put(
    client: httpx.AsyncClient,
    token: str,
    targets: list[dict[str, str]],
    staff_id: UUID = STAFF_ID,
    **extra: Any,
) -> httpx.Response:
    return await client.put(url(staff_id), headers=auth(token), json={"targets": targets, **extra})


async def events(engine: AsyncEngine) -> list[tuple[str, int, str]]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT event_type, aggregate_version, payload ->> 'target_id' AS target "
                "FROM outbox_events WHERE aggregate_type = 'staff_assignment' "
                "ORDER BY aggregate_version, created_at, id"
            )
        )
        return [(row.event_type, row.aggregate_version, row.target) for row in rows]


async def scalar(engine: AsyncEngine, query: str) -> Any:
    async with engine.connect() as connection:
        return await connection.scalar(sa.text(query))


# ------------------------------------------------------------------ who may call


@pytest.mark.usefixtures("accounts")
async def test_a_token_is_required(client: httpx.AsyncClient) -> None:
    assert (await client.get(url())).status_code == 401
    assert (await client.put(url(), json={"targets": []})).status_code == 401


@pytest.mark.usefixtures("accounts")
@pytest.mark.parametrize("token", ["tok-patient", "tok-doctor", "tok-staff"])
async def test_only_administrators_manage_assignments(
    client: httpx.AsyncClient, token: str
) -> None:
    read = await client.get(url(), headers=auth(token))
    write = await put(client, token, [ref("DOCTOR", DOC_A)])
    assert [read.status_code, write.status_code] == [403, 403]
    assert {read.json()["code"], write.json()["code"]} == {"FORBIDDEN"}


# ------------------------------------------------------------------------ reading


@pytest.mark.usefixtures("accounts")
async def test_a_new_staff_member_has_an_empty_set_at_version_zero(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(url(), headers=auth("tok-admin"))
    assert response.status_code == 200
    assert response.json() == {"staff_user_id": str(STAFF_ID), "targets": [], "version": 0}


@pytest.mark.usefixtures("accounts")
async def test_unknown_account_is_404_and_a_non_staff_account_reads_empty(
    client: httpx.AsyncClient,
) -> None:
    unknown = await client.get(url(uuid4()), headers=auth("tok-admin"))
    assert (unknown.status_code, unknown.json()["code"]) == (404, "USER_NOT_FOUND")
    doctor = await client.get(url(DOCTOR_ID), headers=auth("tok-admin"))
    assert (doctor.status_code, doctor.json()["targets"]) == (200, [])
    assert (await client.get(url(uuid4()).replace("assignments", "x"))).status_code == 404


# ---------------------------------------------------------------------- replacing


@pytest.mark.usefixtures("accounts")
async def test_assigning_targets_stores_them_and_emits_ordered_events(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    response = await client.put(
        url(),
        headers={**auth("tok-admin"), "X-Correlation-ID": "trace-staff"},
        json={"targets": [ref("FACILITY", FAC_A), ref("DOCTOR", DOC_B), ref("DOCTOR", DOC_A)]},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["version"] == 3
    assert body["targets"] == [
        ref("DOCTOR", DOC_A),
        ref("DOCTOR", DOC_B),
        ref("FACILITY", FAC_A),
    ]
    assert await events(engine) == [
        ("StaffAssigned", 1, str(DOC_A)),
        ("StaffAssigned", 2, str(DOC_B)),
        ("StaffAssigned", 3, str(FAC_A)),
    ]
    assert await scalar(engine, "SELECT count(*) FROM staff_assignments") == 3
    assert (
        await scalar(
            engine,
            "SELECT DISTINCT correlation_id FROM outbox_events "
            "WHERE aggregate_type = 'staff_assignment'",
        )
        == "trace-staff"
    )
    audit = await scalar(
        engine,
        "SELECT details::text FROM admin_audit_log WHERE action = 'staff.assignments_replaced'",
    )
    assert '"added": 3' in audit
    assert '"removed": 0' in audit
    assert '"total": 3' in audit


@pytest.mark.usefixtures("accounts")
async def test_replacing_unassigns_first_then_assigns(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await put(client, "tok-admin", [ref("DOCTOR", DOC_A), ref("FACILITY", FAC_A)])

    response = await put(client, "tok-super", [ref("DOCTOR", DOC_B), ref("FACILITY", FAC_A)])

    assert response.status_code == 200
    assert response.json()["version"] == 4
    assert (await events(engine))[2:] == [
        ("StaffUnassigned", 3, str(DOC_A)),
        ("StaffAssigned", 4, str(DOC_B)),
    ]


@pytest.mark.usefixtures("accounts")
async def test_sending_the_same_set_again_changes_nothing(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    targets = [ref("DOCTOR", DOC_A)]
    first = await put(client, "tok-admin", targets)
    second = await put(client, "tok-admin", targets)

    assert (first.status_code, second.status_code) == (200, 200)
    assert second.json() == first.json()
    assert len(await events(engine)) == 1


@pytest.mark.usefixtures("accounts")
async def test_duplicate_targets_collapse(client: httpx.AsyncClient, engine: AsyncEngine) -> None:
    response = await put(client, "tok-admin", [ref("DOCTOR", DOC_A), ref("DOCTOR", DOC_A)])
    assert response.json()["targets"] == [ref("DOCTOR", DOC_A)]
    assert len(await events(engine)) == 1


@pytest.mark.usefixtures("accounts")
async def test_an_empty_set_clears_the_assignments(
    client: httpx.AsyncClient, engine: AsyncEngine
) -> None:
    await put(client, "tok-admin", [ref("DOCTOR", DOC_A), ref("FACILITY", FAC_A)])

    response = await put(client, "tok-admin", [])

    assert response.json()["targets"] == []
    assert [event[0] for event in await events(engine)][2:] == ["StaffUnassigned"] * 2
    assert await scalar(engine, "SELECT count(*) FROM staff_assignments") == 0


# ------------------------------------------------------------ versions and races


@pytest.mark.usefixtures("accounts")
async def test_optimistic_locking_with_the_version_from_a_read(client: httpx.AsyncClient) -> None:
    current = (await client.get(url(), headers=auth("tok-admin"))).json()["version"]
    ok = await put(client, "tok-admin", [ref("DOCTOR", DOC_A)], version=current)
    assert (ok.status_code, ok.json()["version"]) == (200, 1)

    stale = await put(client, "tok-admin", [ref("DOCTOR", DOC_B)], version=current)
    assert (stale.status_code, stale.json()["code"]) == (409, "VERSION_CONFLICT")
    assert (await client.get(url(), headers=auth("tok-admin"))).json()["targets"] == [
        ref("DOCTOR", DOC_A)
    ]


@pytest.mark.usefixtures("accounts")
async def test_two_concurrent_updates_with_the_same_version_have_one_winner(
    client: httpx.AsyncClient,
) -> None:
    first, second = await asyncio.gather(
        put(client, "tok-admin", [ref("DOCTOR", DOC_A)], version=0),
        put(client, "tok-super", [ref("DOCTOR", DOC_B)], version=0),
    )
    assert sorted([first.status_code, second.status_code]) == [200, 409]
    loser = first if first.status_code == 409 else second
    assert loser.json()["code"] == "VERSION_CONFLICT"


# ---------------------------------------------------------------- business rules


@pytest.mark.usefixtures("accounts")
async def test_only_staff_accounts_can_receive_targets(client: httpx.AsyncClient) -> None:
    for account in (DOCTOR_ID, PATIENT_ID, ADMIN_ID):
        response = await put(client, "tok-admin", [ref("DOCTOR", DOC_A)], staff_id=account)
        assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")
    cleared = await put(client, "tok-admin", [], staff_id=DOCTOR_ID)
    assert (cleared.status_code, cleared.json()["version"]) == (200, 0)


@pytest.mark.usefixtures("accounts")
async def test_unknown_staff_member_is_404(client: httpx.AsyncClient) -> None:
    response = await put(client, "tok-admin", [ref("DOCTOR", DOC_A)], staff_id=uuid4())
    assert (response.status_code, response.json()["code"]) == (404, "USER_NOT_FOUND")


@pytest.mark.usefixtures("accounts")
async def test_deactivated_staff_keep_their_targets_but_cannot_receive_new_ones(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork]
) -> None:
    await put(client, "tok-admin", [ref("DOCTOR", DOC_A)])
    async with new_uow() as uow:
        staff = await uow.users.get(STAFF_ID)
        assert staff is not None
        staff.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(staff)
        await uow.commit()

    assert (await client.get(url(), headers=auth("tok-admin"))).json()["targets"] == [
        ref("DOCTOR", DOC_A)
    ]
    blocked = await put(client, "tok-admin", [ref("DOCTOR", DOC_B)])
    assert (blocked.status_code, blocked.json()["code"]) == (403, "ACCOUNT_DEACTIVATED")
    cleared = await put(client, "tok-admin", [])
    assert (cleared.status_code, cleared.json()["targets"]) == (200, [])


# ------------------------------------------------------------------- validation


@pytest.mark.usefixtures("accounts")
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"targets": "everything"},
        {"targets": [{"kind": "CLINIC", "id": str(DOC_A)}]},
        {"targets": [{"kind": "DOCTOR", "id": "not-a-uuid"}]},
        {"targets": [{"kind": "DOCTOR", "id": str(DOC_A), "name": "x"}]},
        {"targets": [], "extra": 1},
        {"targets": [], "version": -1},
        {"targets": [{"kind": "DOCTOR", "id": str(uuid4())} for _ in range(201)]},
    ],
)
async def test_invalid_bodies_are_400(client: httpx.AsyncClient, body: dict[str, Any]) -> None:
    response = await client.put(url(), headers=auth("tok-admin"), json=body)
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")


@pytest.mark.usefixtures("accounts")
async def test_openapi_documents_the_assignment_endpoints(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    assert set(spec["paths"]["/api/v1/admin/staff/{staff_id}/assignments"]) == {"get", "put"}
    assert "ReplaceAssignmentsRequest" in spec["components"]["schemas"]
