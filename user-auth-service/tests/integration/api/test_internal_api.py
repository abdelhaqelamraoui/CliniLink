from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import httpx
import pytest
import pytest_asyncio

from src.application.auth import Principal
from src.application.ports import UnitOfWork
from src.domain.value_objects import AssignmentTarget, RoleName, TargetKind
from src.infrastructure.seed_data import load_role_policy
from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container
from tests.fakes.auth import FakeTokenValidator, principal
from tests.integration.api.conftest import POLICY_FILE, TEST_INTERNAL_KEY
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

ADMIN_ID = UUID("ad000000-0000-4000-8000-000000000001")
STAFF_A = UUID("57000000-0000-4000-8000-00000000000a")
STAFF_B = UUID("57000000-0000-4000-8000-00000000000b")
STAFF_C = UUID("57000000-0000-4000-8000-00000000000c")  # STAFF without targets
DOCTOR_ID = UUID("d0000000-0000-4000-8000-000000000004")
DOC_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
DOC_B = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2")
FAC_A = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb1")
KEY = {"X-Internal-Api-Key": TEST_INTERNAL_KEY}
SNAPSHOT = "/internal/v1/staff-assignments"


def context_url(user_id: UUID) -> str:
    return f"/internal/v1/users/{user_id}/authorization-context"


@pytest_asyncio.fixture
async def world(new_uow: Callable[[], UnitOfWork]) -> None:
    async with new_uow() as uow:
        admin = new_account(email="admin@clinilink.test", role=RoleName.ADMIN, user_id=ADMIN_ID)
        doctor = new_account(email="doctor@clinilink.test", role=RoleName.DOCTOR, user_id=DOCTOR_ID)
        staff_a = new_account(email="staff.a@clinilink.test", role=RoleName.STAFF, user_id=STAFF_A)
        staff_b = new_account(email="staff.b@clinilink.test", role=RoleName.STAFF, user_id=STAFF_B)
        staff_c = new_account(email="staff.c@clinilink.test", role=RoleName.STAFF, user_id=STAFF_C)
        for account in (admin, doctor, staff_a, staff_b, staff_c):
            await uow.users.save(account)
        for staff, targets in (
            (
                staff_a,
                [
                    AssignmentTarget(TargetKind.DOCTOR, DOC_A),
                    AssignmentTarget(TargetKind.FACILITY, FAC_A),
                ],
            ),
            (staff_b, [AssignmentTarget(TargetKind.DOCTOR, DOC_B)]),
        ):
            assignment = await uow.staff_assignments.get(staff.id)
            assignment.replace_targets(targets, actor=SUPER_ADMIN, staff=staff, now=LATER)
            await uow.staff_assignments.save(assignment)
        await uow.commit()


# ------------------------------------------------------------------ the key guard


@pytest.mark.usefixtures("world")
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"X-Internal-Api-Key": ""},
        {"X-Internal-Api-Key": "wrong-key"},
        {"X-Internal-Api-Key": TEST_INTERNAL_KEY + "x"},
        {"X-Internal-Api-Key": TEST_INTERNAL_KEY[:-1]},
        {"Authorization": "Bearer a-valid-looking-user-token"},
    ],
)
async def test_internal_endpoints_reject_missing_or_wrong_keys(
    client: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    for path in (SNAPSHOT, context_url(STAFF_A)):
        response = await client.get(path, headers=headers)
        assert (response.status_code, response.json()["code"]) == (401, "UNAUTHENTICATED")


@pytest.mark.usefixtures("world")
async def test_without_a_configured_key_nothing_gets_in(
    new_uow: Callable[[], UnitOfWork],
) -> None:
    async def database_ok() -> None:
        return None

    app = create_app(
        Container(
            uow_factory=new_uow,
            token_validator=FakeTokenValidator(),
            check_database=database_ok,
            internal_api_key=None,
        )
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as unconfigured:
        response = await unconfigured.get(SNAPSHOT, headers=KEY)
    assert response.status_code == 401


@pytest.mark.usefixtures("world")
async def test_a_user_token_is_not_an_internal_credential(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    validator.add("tok-admin", principal(ADMIN_ID, roles=frozenset({RoleName.ADMIN})))
    response = await client.get(SNAPSHOT, headers={"Authorization": "Bearer tok-admin"})
    assert response.status_code == 401


SERVICE_ACCOUNT = UUID("5e000000-0000-4000-8000-000000000001")


def service_token(client_id: str | None) -> Principal:
    return principal(
        SERVICE_ACCOUNT,
        email=None,
        first_name=None,
        last_name=None,
        roles=frozenset(),
        client_id=client_id,
    )


@pytest.mark.usefixtures("world")
async def test_an_allowed_service_account_token_gets_in(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    validator.add("tok-notification", service_token("notification-service"))
    response = await client.get(SNAPSHOT, headers={"Authorization": "Bearer tok-notification"})
    assert response.status_code == 200


@pytest.mark.usefixtures("world")
@pytest.mark.parametrize("client_id", ["some-other-service", None])
async def test_a_service_account_that_is_not_allowed_is_refused(
    client: httpx.AsyncClient, validator: FakeTokenValidator, client_id: str | None
) -> None:
    validator.add("tok-other", service_token(client_id))
    response = await client.get(SNAPSHOT, headers={"Authorization": "Bearer tok-other"})
    assert (response.status_code, response.json()["code"]) == (401, "UNAUTHENTICATED")


@pytest.mark.usefixtures("world")
async def test_an_invalid_token_is_refused_even_with_a_valid_key(
    client: httpx.AsyncClient,
) -> None:
    headers = {**KEY, "Authorization": "Bearer not-a-known-token"}
    response = await client.get(SNAPSHOT, headers=headers)
    assert response.status_code == 401


# ------------------------------------------------------------------------ contact


@pytest.mark.usefixtures("world")
async def test_contact_of_an_active_user(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/internal/v1/users/{DOCTOR_ID}/contact", headers=KEY)

    body = response.json()
    assert response.status_code == 200
    assert body["user_id"] == str(DOCTOR_ID)
    assert (body["status"], body["email"]) == ("ACTIVE", "doctor@clinilink.test")
    assert body["first_name"] and body["last_name"]


async def test_contact_of_a_deactivated_user_has_no_email(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork]
) -> None:
    async with new_uow() as uow:
        patient = new_account(email="gone@clinilink.test", role=RoleName.PATIENT)
        await uow.users.save(patient)
        await uow.commit()
    async with new_uow() as uow:
        stored = await uow.users.get(patient.id)
        assert stored is not None
        stored.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(stored)
        await uow.commit()

    response = await client.get(f"/internal/v1/users/{patient.id}/contact", headers=KEY)

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["email"]) == ("DEACTIVATED", None)


@pytest.mark.usefixtures("world")
async def test_contact_of_an_unknown_user_is_404(client: httpx.AsyncClient) -> None:
    unknown = UUID("00000000-0000-4000-8000-0000000000ff")
    response = await client.get(f"/internal/v1/users/{unknown}/contact", headers=KEY)
    assert response.status_code == 404


# ------------------------------------------------------------ authorization context


@pytest.mark.usefixtures("world")
async def test_context_of_a_staff_member_includes_permissions_and_assignments(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(context_url(STAFF_A), headers=KEY)

    body = response.json()
    assert response.status_code == 200
    assert body["user_id"] == str(STAFF_A)
    assert (body["status"], body["roles"]) == ("ACTIVE", ["STAFF"])
    assert body["permissions"] == ["profile:read:self", "profile:update:self"]
    assert body["staff_assignments"] == [
        {"kind": "DOCTOR", "id": str(DOC_A)},
        {"kind": "FACILITY", "id": str(FAC_A)},
    ]
    assert body["staff_assignments_version"] == 2
    assert body["version"] == 1


@pytest.mark.usefixtures("world")
async def test_permissions_follow_the_policy_file(client: httpx.AsyncClient) -> None:
    policy = {role.name: role for role in load_role_policy(POLICY_FILE).roles}
    expected = sorted(p.code for p in policy[RoleName.ADMIN].permissions)

    body = (await client.get(context_url(ADMIN_ID), headers=KEY)).json()

    assert body["permissions"] == expected
    assert "user:read:any" in body["permissions"]
    assert body["staff_assignments"] == []


@pytest.mark.usefixtures("world")
async def test_only_staff_carry_assignments(client: httpx.AsyncClient) -> None:
    doctor = (await client.get(context_url(DOCTOR_ID), headers=KEY)).json()
    empty_staff = (await client.get(context_url(STAFF_C), headers=KEY)).json()
    assert doctor["staff_assignments"] == []
    assert (empty_staff["staff_assignments"], empty_staff["staff_assignments_version"]) == ([], 0)


@pytest.mark.usefixtures("world")
async def test_a_deactivated_account_has_no_permissions_and_no_assignments(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork]
) -> None:
    async with new_uow() as uow:
        staff = await uow.users.get(STAFF_A)
        assert staff is not None
        staff.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(staff)
        await uow.commit()

    body = (await client.get(context_url(STAFF_A), headers=KEY)).json()

    assert body["status"] == "DEACTIVATED"
    assert body["roles"] == ["STAFF"]
    assert (body["permissions"], body["staff_assignments"]) == ([], [])


@pytest.mark.usefixtures("world")
async def test_context_errors_and_privacy(client: httpx.AsyncClient) -> None:
    unknown = await client.get(context_url(UUID(int=12345)), headers=KEY)
    assert (unknown.status_code, unknown.json()["code"]) == (404, "USER_NOT_FOUND")
    assert (
        await client.get("/internal/v1/users/not-a-uuid/authorization-context", headers=KEY)
    ).status_code == 400
    assert "@" not in (await client.get(context_url(STAFF_A), headers=KEY)).text


# ------------------------------------------------------------------------ snapshot


async def test_the_snapshot_of_an_empty_system_is_empty(client: httpx.AsyncClient) -> None:
    body = (await client.get(SNAPSHOT, headers=KEY)).json()
    assert body["data"] == []
    assert body["pagination"] == {"page": 1, "limit": 100, "total_records": 0, "total_pages": 0}


@pytest.mark.usefixtures("world")
async def test_the_snapshot_lists_staff_with_targets_in_staff_id_order(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(SNAPSHOT, headers=KEY)

    body = response.json()
    assert response.status_code == 200
    assert [item["staff_user_id"] for item in body["data"]] == [str(STAFF_A), str(STAFF_B)]
    first, second = body["data"]
    assert (first["status"], first["version"]) == ("ACTIVE", 2)
    assert first["targets"] == [
        {"kind": "DOCTOR", "id": str(DOC_A)},
        {"kind": "FACILITY", "id": str(FAC_A)},
    ]
    assert (second["version"], len(second["targets"])) == (1, 1)
    assert body["pagination"]["total_records"] == 2
    assert "generated_at" in body
    assert "@" not in response.text


@pytest.mark.usefixtures("world")
async def test_the_snapshot_is_paginated(client: httpx.AsyncClient) -> None:
    first = (await client.get(f"{SNAPSHOT}?limit=1&page=1", headers=KEY)).json()
    second = (await client.get(f"{SNAPSHOT}?limit=1&page=2", headers=KEY)).json()
    beyond = (await client.get(f"{SNAPSHOT}?limit=1&page=3", headers=KEY)).json()

    assert [item["staff_user_id"] for item in first["data"]] == [str(STAFF_A)]
    assert [item["staff_user_id"] for item in second["data"]] == [str(STAFF_B)]
    assert beyond["data"] == []
    assert first["pagination"] == {"page": 1, "limit": 1, "total_records": 2, "total_pages": 2}


@pytest.mark.usefixtures("world")
@pytest.mark.parametrize("query", ["page=0", "limit=0", "limit=501", "page=x"])
async def test_snapshot_pagination_is_validated(client: httpx.AsyncClient, query: str) -> None:
    response = await client.get(f"{SNAPSHOT}?{query}", headers=KEY)
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")


@pytest.mark.usefixtures("world")
async def test_the_snapshot_reports_deactivated_staff_with_their_status(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork]
) -> None:
    async with new_uow() as uow:
        staff = await uow.users.get(STAFF_B)
        assert staff is not None
        staff.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(staff)
        await uow.commit()

    body = (await client.get(SNAPSHOT, headers=KEY)).json()

    by_id = {item["staff_user_id"]: item for item in body["data"]}
    assert by_id[str(STAFF_B)]["status"] == "DEACTIVATED"
    assert len(by_id[str(STAFF_B)]["targets"]) == 1  # kept; consumers must honour the status


@pytest.mark.usefixtures("world")
async def test_openapi_documents_the_internal_endpoints_and_their_scheme(
    client: httpx.AsyncClient,
) -> None:
    spec = (await client.get("/openapi.json")).json()
    assert "/internal/v1/staff-assignments" in spec["paths"]
    assert "/internal/v1/users/{user_id}/authorization-context" in spec["paths"]
    scheme = spec["components"]["securitySchemes"]["InternalApiKey"]
    assert (scheme["type"], scheme["in"], scheme["name"]) == (
        "apiKey",
        "header",
        "X-Internal-Api-Key",
    )
