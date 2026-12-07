from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.idempotency import request_fingerprint
from src.application.ports import UnitOfWork
from src.domain.errors import IdentityProviderUnavailableError
from src.domain.value_objects import RoleName
from src.interfaces.api.admin_schemas import CreateUserRequest
from tests.fakes.auth import FakeTokenValidator, principal
from tests.fakes.identity import FakeIdentityProvider
from tests.integration.api.conftest import FIXED_NOW
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

ADMIN_ID = UUID("ad000000-0000-4000-8000-000000000001")
SUPER_ID = UUID("5a000000-0000-4000-8000-000000000002")
PATIENT_ID = UUID("ca000000-0000-4000-8000-000000000003")
URL = "/api/v1/admin/users"


@pytest_asyncio.fixture
async def actors(new_uow: Callable[[], UnitOfWork], validator: FakeTokenValidator) -> None:
    async with new_uow() as uow:
        await uow.users.save(
            new_account(email="admin@clinilink.test", role=RoleName.ADMIN, user_id=ADMIN_ID)
        )
        await uow.users.save(
            new_account(email="super@clinilink.test", role=RoleName.SUPER_ADMIN, user_id=SUPER_ID)
        )
        await uow.users.save(new_account(email="patient@clinilink.test", user_id=PATIENT_ID))
        await uow.commit()
    for token, user_id, role in (
        ("tok-admin", ADMIN_ID, RoleName.ADMIN),
        ("tok-super", SUPER_ID, RoleName.SUPER_ADMIN),
        ("tok-patient", PATIENT_ID, RoleName.PATIENT),
    ):
        validator.add(token, principal(user_id, roles=frozenset({role})))


def auth(token: str, key: UUID | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if key is not None:
        headers["Idempotency-Key"] = str(key)
    return headers


def doctor(**overrides: Any) -> dict[str, Any]:
    return {
        "email": "New.Doctor@Clinilink.test",
        "first_name": "New",
        "last_name": "Doctor",
        "role": "DOCTOR",
        **overrides,
    }


async def create(client: httpx.AsyncClient, token: str, body: dict[str, Any], key: UUID):  # type: ignore[no-untyped-def]
    return await client.post(URL, headers=auth(token, key), json=body)


async def scalar(engine: AsyncEngine, query: str) -> Any:
    async with engine.connect() as connection:
        return await connection.scalar(sa.text(query))


# ------------------------------------------------------------ who may call what


async def test_a_token_is_required(client: httpx.AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401
    assert (await client.post(URL, json=doctor())).status_code == 401


@pytest.mark.usefixtures("actors")
async def test_callers_without_an_ms1_profile_are_forbidden(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    validator.add("tok-ghost", principal(uuid4(), roles=frozenset({RoleName.ADMIN})))
    response = await client.get(URL, headers=auth("tok-ghost"))
    assert response.status_code == 403
    assert response.json()["code"] == "FORBIDDEN"


@pytest.mark.usefixtures("actors")
async def test_patients_cannot_use_admin_endpoints(
    client: httpx.AsyncClient, identity: FakeIdentityProvider
) -> None:
    assert (await client.get(URL, headers=auth("tok-patient"))).status_code == 403
    assert (await client.get(f"{URL}/{ADMIN_ID}", headers=auth("tok-patient"))).status_code == 403
    response = await create(client, "tok-patient", doctor(), uuid4())
    assert (response.status_code, response.json()["code"]) == (403, "FORBIDDEN")
    assert identity.calls == []


@pytest.mark.usefixtures("actors")
async def test_the_database_role_wins_over_the_token_roles(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    validator.add("tok-liar", principal(PATIENT_ID, roles=frozenset({RoleName.SUPER_ADMIN})))
    assert (await client.get(URL, headers=auth("tok-liar"))).status_code == 403


@pytest.mark.usefixtures("actors")
async def test_deactivated_admins_are_blocked(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork]
) -> None:
    async with new_uow() as uow:
        admin = await uow.users.get(ADMIN_ID)
        assert admin is not None
        admin.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(admin)
        await uow.commit()
    response = await client.get(URL, headers=auth("tok-admin"))
    assert (response.status_code, response.json()["code"]) == (403, "ACCOUNT_DEACTIVATED")


# --------------------------------------------------------------------- reading


@pytest.mark.usefixtures("actors")
async def test_admin_lists_accounts_with_pagination(client: httpx.AsyncClient) -> None:
    response = await client.get(URL, headers=auth("tok-admin"))
    body = response.json()
    assert response.status_code == 200
    assert body["pagination"] == {"page": 1, "limit": 20, "total_records": 3, "total_pages": 1}
    assert {item["email"] for item in body["data"]} == {
        "admin@clinilink.test",
        "super@clinilink.test",
        "patient@clinilink.test",
    }

    page_two = (await client.get(f"{URL}?limit=2&page=2", headers=auth("tok-admin"))).json()
    assert len(page_two["data"]) == 1
    assert page_two["pagination"]["total_pages"] == 2


@pytest.mark.usefixtures("actors")
async def test_filters(client: httpx.AsyncClient) -> None:
    async def emails(query: str) -> list[str]:
        response = await client.get(f"{URL}?{query}", headers=auth("tok-super"))
        assert response.status_code == 200
        return [item["email"] for item in response.json()["data"]]

    assert await emails("q=PATIENT") == ["patient@clinilink.test"]
    assert await emails("role=ADMIN") == ["admin@clinilink.test"]
    assert await emails("status=DEACTIVATED") == []
    assert await emails("q=%25") == []  # a percent sign is not a wildcard


@pytest.mark.usefixtures("actors")
@pytest.mark.parametrize(
    "query", ["limit=101", "limit=0", "page=0", "role=ROOT", "status=BANNED", f"q={'x' * 101}"]
)
async def test_invalid_query_parameters_are_400(client: httpx.AsyncClient, query: str) -> None:
    response = await client.get(f"{URL}?{query}", headers=auth("tok-admin"))
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")


@pytest.mark.usefixtures("actors")
async def test_read_one_account(client: httpx.AsyncClient) -> None:
    found = await client.get(f"{URL}/{PATIENT_ID}", headers=auth("tok-admin"))
    assert (found.status_code, found.json()["email"]) == (200, "patient@clinilink.test")
    missing = await client.get(f"{URL}/{uuid4()}", headers=auth("tok-admin"))
    assert (missing.status_code, missing.json()["code"]) == (404, "USER_NOT_FOUND")
    assert (await client.get(f"{URL}/not-a-uuid", headers=auth("tok-admin"))).status_code == 400


# -------------------------------------------------------------------- creating


@pytest.mark.usefixtures("actors")
async def test_admin_creates_a_doctor(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    response = await client.post(
        URL,
        headers={**auth("tok-admin", uuid4()), "X-Correlation-ID": "trace-create"},
        json=doctor(phone="+33 6 12 34 56 78"),
    )

    body = response.json()
    assert response.status_code == 201
    assert (body["email"], body["role"], body["status"]) == (
        "new.doctor@clinilink.test",
        "DOCTOR",
        "ACTIVE",
    )
    assert body["phone"] == "+33612345678"
    assert body["setup_email_sent"] is True
    assert "idempotent-replayed" not in response.headers

    (remote,) = identity.users.values()
    assert (remote.enabled, remote.roles, remote.has_default_role) == (
        True,
        {RoleName.DOCTOR},
        False,
    )
    assert await scalar(
        engine,
        "SELECT created_by FROM (SELECT payload ->> 'created_by' AS "
        "created_by FROM outbox_events WHERE event_type = 'UserAccountCreated' "
        "AND correlation_id = 'trace-create') t",
    ) == str(ADMIN_ID)
    assert (
        await scalar(
            engine, "SELECT count(*) FROM admin_audit_log " "WHERE action = 'user.created'"
        )
        == 1
    )


@pytest.mark.usefixtures("actors")
async def test_the_same_request_with_the_same_key_is_replayed(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    key = uuid4()
    first = await create(client, "tok-admin", doctor(), key)
    second = await create(client, "tok-admin", doctor(), key)

    assert (first.status_code, second.status_code) == (201, 201)
    assert second.headers["idempotent-replayed"] == "true"
    assert second.json()["id"] == first.json()["id"]
    assert identity.calls.count("create_user") == 1
    assert await scalar(engine, "SELECT count(*) FROM users WHERE email LIKE 'new.doctor%'") == 1


@pytest.mark.usefixtures("actors")
async def test_the_same_key_with_another_request_is_422(client: httpx.AsyncClient) -> None:
    key = uuid4()
    await create(client, "tok-admin", doctor(), key)
    response = await create(client, "tok-admin", doctor(role="STAFF"), key)
    assert (response.status_code, response.json()["code"]) == (422, "IDEMPOTENCY_KEY_REUSED")


@pytest.mark.usefixtures("actors")
async def test_a_request_that_is_still_running_is_409(
    client: httpx.AsyncClient, new_uow: Callable[[], UnitOfWork]
) -> None:
    key = uuid4()
    payload = CreateUserRequest(**doctor()).model_dump(mode="json")
    async with new_uow() as uow:
        await uow.idempotency.begin(
            actor_id=ADMIN_ID,
            key=key,
            method="POST",
            path=URL,
            fingerprint=request_fingerprint("POST", URL, payload),
            now=FIXED_NOW,
            ttl_seconds=86400,
            in_progress_timeout_seconds=120,
        )
        await uow.commit()

    response = await create(client, "tok-admin", doctor(), key)

    assert (response.status_code, response.json()["code"]) == (409, "REQUEST_IN_PROGRESS")


@pytest.mark.usefixtures("actors")
@pytest.mark.parametrize("headers_key", [None, "not-a-uuid"])
async def test_the_idempotency_key_is_required_and_must_be_a_uuid(
    client: httpx.AsyncClient, headers_key: str | None
) -> None:
    headers = auth("tok-admin")
    if headers_key is not None:
        headers["Idempotency-Key"] = headers_key
    response = await client.post(URL, headers=headers, json=doctor())
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")
    assert response.json()["errors"][0]["field"].lower().endswith("idempotency-key")


@pytest.mark.usefixtures("actors")
async def test_an_admin_cannot_create_privileged_roles_and_the_key_stays_usable(
    client: httpx.AsyncClient, identity: FakeIdentityProvider
) -> None:
    key = uuid4()
    refused = await create(client, "tok-admin", doctor(role="ADMIN"), key)
    assert (refused.status_code, refused.json()["code"]) == (403, "ROLE_NOT_ASSIGNABLE")
    assert identity.calls == []

    retried = await create(client, "tok-admin", doctor(), key)  # the failed key was released
    assert retried.status_code == 201


@pytest.mark.usefixtures("actors")
async def test_super_admin_can_create_an_admin(
    client: httpx.AsyncClient, identity: FakeIdentityProvider
) -> None:
    response = await create(client, "tok-super", doctor(role="ADMIN"), uuid4())
    assert response.status_code == 201
    assert next(iter(identity.users.values())).roles == {RoleName.ADMIN}


@pytest.mark.usefixtures("actors")
async def test_an_email_already_in_use_is_409(client: httpx.AsyncClient) -> None:
    response = await create(client, "tok-admin", doctor(email="patient@clinilink.test"), uuid4())
    assert (response.status_code, response.json()["code"]) == (409, "EMAIL_ALREADY_REGISTERED")


@pytest.mark.usefixtures("actors")
async def test_keycloak_outage_is_503_and_the_same_key_works_after_recovery(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, engine: AsyncEngine
) -> None:
    key = uuid4()
    identity.failures["create_user"] = IdentityProviderUnavailableError("down")
    failed = await create(client, "tok-admin", doctor(), key)
    assert (failed.status_code, failed.json()["code"]) == (503, "IDENTITY_PROVIDER_UNAVAILABLE")
    assert await scalar(engine, "SELECT count(*) FROM users WHERE email LIKE 'new.doctor%'") == 0

    del identity.failures["create_user"]
    recovered = await create(client, "tok-admin", doctor(), key)
    assert recovered.status_code == 201


@pytest.mark.usefixtures("actors")
async def test_a_failed_setup_email_still_creates_the_account(
    client: httpx.AsyncClient, identity: FakeIdentityProvider
) -> None:
    identity.failures["send_account_setup_email"] = IdentityProviderUnavailableError("smtp down")
    response = await create(client, "tok-admin", doctor(), uuid4())
    assert response.status_code == 201
    assert response.json()["setup_email_sent"] is False


@pytest.mark.usefixtures("actors")
@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"first_name": ""},
        {"role": "ROOT"},
        {"phone": "0612345678"},
        {"date_of_birth": "2999-01-01"},
        {"unknown_field": 1},
    ],
)
async def test_invalid_bodies_are_400_and_touch_nothing(
    client: httpx.AsyncClient, identity: FakeIdentityProvider, overrides: dict[str, Any]
) -> None:
    response = await create(client, "tok-admin", doctor(**overrides), uuid4())
    assert (response.status_code, response.json()["code"]) == (400, "VALIDATION_FAILED")
    assert identity.calls == []


@pytest.mark.usefixtures("actors")
async def test_openapi_documents_the_admin_endpoints(client: httpx.AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    operations = spec["paths"][URL]
    assert set(operations) == {"get", "post"}
    parameters = {parameter["name"] for parameter in operations["post"]["parameters"]}
    assert "Idempotency-Key" in parameters
    assert set(spec["paths"][f"{URL}/{{user_id}}"]) == {"get"}
