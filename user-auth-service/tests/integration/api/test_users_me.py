from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import httpx
import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.ports import UnitOfWork
from src.domain.errors import IdentityProviderUnavailableError
from src.domain.value_objects import RoleName
from tests.fakes.auth import FakeTokenValidator, principal
from tests.fakes.identity import FakeIdentityProvider
from tests.integration.persistence.helpers import LATER, SUPER_ADMIN, new_account

pytestmark = pytest.mark.integration

USER_A = UUID("a0000000-0000-4000-8000-000000000001")
USER_B = UUID("b0000000-0000-4000-8000-000000000002")
URL = "/api/v1/users/me"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register(validator: FakeTokenValidator, token: str, user_id: UUID, **kwargs: object) -> None:
    validator.add(token, principal(user_id, **kwargs))  # type: ignore[arg-type]


async def provision(client: httpx.AsyncClient, token: str, body: dict[str, object] | None = None):  # type: ignore[no-untyped-def]
    return await client.post(URL, headers=auth(token), json=body)


async def outbox_events(engine: AsyncEngine) -> list[tuple[str, str | None]]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT event_type, correlation_id FROM outbox_events ORDER BY created_at, id")
        )
        return [(row.event_type, row.correlation_id) for row in rows]


# ---  authentication


async def test_missing_token_is_a_401_problem(client: httpx.AsyncClient) -> None:
    response = await client.get(URL, headers={"X-Correlation-ID": "trace-401"})
    body = response.json()
    assert response.status_code == 401
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["x-correlation-id"] == "trace-401"
    assert (body["code"], body["status"], body["instance"]) == ("UNAUTHENTICATED", 401, URL)
    assert body["correlation_id"] == "trace-401"
    assert body["type"] == "https://clinilink.com/errors/unauthenticated"


async def test_unknown_token_is_a_401(client: httpx.AsyncClient) -> None:
    response = await client.get(URL, headers=auth("not-a-valid-token"))
    assert response.status_code == 401
    assert response.json()["detail"] == "The access token is missing, invalid or expired."


async def test_non_bearer_scheme_is_a_401(client: httpx.AsyncClient) -> None:
    response = await client.get(URL, headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert response.status_code == 401


async def test_signing_keys_unavailable_is_a_503(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    validator.unavailable = True
    response = await client.get(URL, headers=auth("anything"))
    assert response.status_code == 503
    assert response.json()["code"] == "IDENTITY_PROVIDER_UNAVAILABLE"


# ---  POST /users/me


async def test_first_call_creates_the_profile(
    client: httpx.AsyncClient, validator: FakeTokenValidator, engine: AsyncEngine
) -> None:
    register(validator, "tok-a", USER_A, email="Pauline@Clinilink.test")

    response = await client.post(
        URL, headers={**auth("tok-a"), "X-Correlation-ID": "trace-1"}, json=None
    )

    body = response.json()
    assert response.status_code == 201
    assert body["id"] == str(USER_A)
    assert body["email"] == "pauline@clinilink.test"
    assert (body["first_name"], body["last_name"]) == ("Pauline", "Martin")
    assert (body["role"], body["status"], body["version"]) == ("PATIENT", "ACTIVE", 1)
    assert await outbox_events(engine) == [("UserAccountCreated", "trace-1")]


async def test_repeating_the_call_is_idempotent(
    client: httpx.AsyncClient, validator: FakeTokenValidator, engine: AsyncEngine
) -> None:
    register(validator, "tok-a", USER_A)
    first = await provision(client, "tok-a")
    second = await provision(client, "tok-a")

    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == first.json()
    assert len(await outbox_events(engine)) == 1


async def test_optional_phone_and_birth_date_are_stored(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    response = await provision(
        client, "tok-a", {"phone": "+33 6 12 34 56 78", "date_of_birth": "1990-05-17"}
    )
    assert response.status_code == 201
    assert response.json()["phone"] == "+33612345678"
    assert response.json()["date_of_birth"] == "1990-05-17"


async def test_invalid_phone_is_a_400_and_nothing_is_stored(
    client: httpx.AsyncClient, validator: FakeTokenValidator, engine: AsyncEngine
) -> None:
    register(validator, "tok-a", USER_A)
    response = await provision(client, "tok-a", {"phone": "0612345678"})
    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_FAILED"
    assert "0612345678" not in response.text  # submitted values are never echoed
    assert (await client.get(URL, headers=auth("tok-a"))).status_code == 404
    assert await outbox_events(engine) == []


async def test_future_birth_date_is_rejected(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    response = await provision(client, "tok-a", {"date_of_birth": "2030-01-01"})
    assert response.status_code == 400


async def test_unknown_body_field_is_rejected(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    response = await provision(client, "tok-a", {"role": "SUPER_ADMIN"})
    assert response.status_code == 400
    assert response.json()["errors"][0]["field"] == "body.role"


@pytest.mark.parametrize(
    ("claims", "expected_status"),
    [
        ({"roles": frozenset({RoleName.DOCTOR})}, 403),
        ({"roles": frozenset({RoleName.PATIENT, RoleName.ADMIN})}, 403),
        ({"roles": frozenset()}, 403),
        ({"email_verified": False}, 403),
        ({"first_name": None}, 400),
        ({"email": None}, 400),
    ],
)
async def test_provisioning_preconditions(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    claims: dict[str, object],
    expected_status: int,
) -> None:
    register(validator, "tok-x", USER_A, **claims)
    response = await provision(client, "tok-x")
    assert response.status_code == expected_status


async def test_email_used_by_another_account_is_a_409(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    new_uow: Callable[[], UnitOfWork],
) -> None:
    async with new_uow() as uow:
        await uow.users.save(new_account(email="pauline@clinilink.test", user_id=USER_B))
        await uow.commit()
    register(validator, "tok-a", USER_A, email="pauline@clinilink.test")

    response = await provision(client, "tok-a")

    assert response.status_code == 409
    assert response.json()["code"] == "EMAIL_ALREADY_REGISTERED"


# ----  GET /users/me


async def test_read_before_provisioning_is_a_404(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    response = await client.get(URL, headers=auth("tok-a"))
    assert response.status_code == 404
    assert response.json()["code"] == "USER_NOT_FOUND"


async def test_each_caller_sees_only_their_own_profile(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A, email="a@clinilink.test", first_name="Alice")
    register(validator, "tok-b", USER_B, email="b@clinilink.test", first_name="Bruno")
    await provision(client, "tok-a")
    await provision(client, "tok-b")

    assert (await client.get(URL, headers=auth("tok-a"))).json()["first_name"] == "Alice"
    assert (await client.get(URL, headers=auth("tok-b"))).json()["first_name"] == "Bruno"


async def test_deactivated_accounts_are_blocked_on_every_endpoint(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    new_uow: Callable[[], UnitOfWork],
) -> None:
    register(validator, "tok-a", USER_A)
    await provision(client, "tok-a")
    async with new_uow() as uow:
        account = await uow.users.get(USER_A)
        assert account is not None
        account.deactivate(actor=SUPER_ADMIN, now=LATER)
        await uow.users.save(account)
        await uow.commit()

    update = {"first_name": "X", "last_name": "Y"}
    responses = [
        await client.get(URL, headers=auth("tok-a")),
        await client.put(URL, headers=auth("tok-a"), json=update),
        await provision(client, "tok-a"),
    ]
    assert [response.status_code for response in responses] == [403, 403, 403]
    assert {response.json()["code"] for response in responses} == {"ACCOUNT_DEACTIVATED"}


# ----  PUT /users/me


async def test_update_changes_the_profile_and_bumps_the_version(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    engine: AsyncEngine,
    identity: FakeIdentityProvider,
) -> None:
    register(validator, "tok-a", USER_A)
    identity.add_user(USER_A, "pauline@clinilink.test", first_name="Pauline", last_name="Martin")
    await provision(client, "tok-a")

    response = await client.put(
        URL,
        headers={**auth("tok-a"), "X-Correlation-ID": "trace-2"},
        json={
            "first_name": "Paulette",
            "last_name": "Martin",
            "phone": "+33612345678",
            "version": 1,
        },
    )

    body = response.json()
    assert response.status_code == 200
    assert (body["first_name"], body["phone"], body["version"]) == ("Paulette", "+33612345678", 2)
    assert body["email"] == "pauline@clinilink.test"
    events = await outbox_events(engine)
    assert events[0][0] == "UserAccountCreated"
    assert events[0][1] is not None
    assert events[1] == ("UserProfileUpdated", "trace-2")
    keycloak = identity.users[USER_A]
    assert (keycloak.first_name, keycloak.last_name) == ("Paulette", "Martin")


async def test_identical_update_is_a_noop_but_repairs_the_keycloak_name(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    engine: AsyncEngine,
    identity: FakeIdentityProvider,
) -> None:
    register(validator, "tok-a", USER_A)
    identity.add_user(USER_A, "pauline@clinilink.test", first_name="Old", last_name="Name")
    await provision(client, "tok-a")
    same = {"first_name": "Pauline", "last_name": "Martin"}

    response = await client.put(URL, headers=auth("tok-a"), json=same)

    assert response.status_code == 200
    assert response.json()["version"] == 1
    assert len(await outbox_events(engine)) == 1
    keycloak = identity.users[USER_A]
    assert (keycloak.first_name, keycloak.last_name) == ("Pauline", "Martin")


async def test_keycloak_failure_saves_nothing(
    client: httpx.AsyncClient,
    validator: FakeTokenValidator,
    engine: AsyncEngine,
    identity: FakeIdentityProvider,
) -> None:
    register(validator, "tok-a", USER_A)
    identity.add_user(USER_A, "pauline@clinilink.test", first_name="Pauline", last_name="Martin")
    await provision(client, "tok-a")
    identity.failures["set_name"] = IdentityProviderUnavailableError("down")

    response = await client.put(
        URL, headers=auth("tok-a"), json={"first_name": "Paulette", "last_name": "Martin"}
    )

    assert response.status_code == 503
    profile = (await client.get(URL, headers=auth("tok-a"))).json()
    assert (profile["first_name"], profile["version"]) == ("Pauline", 1)
    assert len(await outbox_events(engine)) == 1


async def test_email_cannot_be_changed(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    await provision(client, "tok-a")

    response = await client.put(
        URL,
        headers=auth("tok-a"),
        json={"first_name": "Pauline", "last_name": "Martin", "email": "new@clinilink.test"},
    )

    assert response.status_code == 400
    assert response.json()["errors"][0]["field"] == "body.email"
    assert (await client.get(URL, headers=auth("tok-a"))).json()[
        "email"
    ] == "pauline@clinilink.test"


async def test_stale_version_is_a_409(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    await provision(client, "tok-a")
    response = await client.put(
        URL, headers=auth("tok-a"), json={"first_name": "A", "last_name": "B", "version": 99}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "VERSION_CONFLICT"


async def test_update_requires_the_names(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    await provision(client, "tok-a")
    response = await client.put(URL, headers=auth("tok-a"), json={"first_name": "Only"})
    assert response.status_code == 400
    assert response.json()["errors"][0]["field"] == "body.last_name"


async def test_update_before_provisioning_is_a_404(
    client: httpx.AsyncClient, validator: FakeTokenValidator
) -> None:
    register(validator, "tok-a", USER_A)
    response = await client.put(
        URL, headers=auth("tok-a"), json={"first_name": "A", "last_name": "B"}
    )
    assert response.status_code == 404


#   errors, in general


async def test_unknown_route_is_a_problem_document(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/users/someone-else")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "NOT_FOUND"


async def test_wrong_method_is_a_problem_document(client: httpx.AsyncClient) -> None:
    response = await client.delete(URL)
    assert response.status_code == 405
    assert response.json()["code"] == "METHOD_NOT_ALLOWED"


async def test_unexpected_failure_is_a_generic_500(
    validator: FakeTokenValidator,
) -> None:
    from src.interfaces.api.app import create_app
    from src.interfaces.api.dependencies import Container

    def broken_uow() -> UnitOfWork:
        raise RuntimeError("secret internal detail")

    async def database_ok() -> None:
        return None

    register(validator, "tok-a", USER_A)
    app = create_app(Container(broken_uow, validator, database_ok))
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as broken_client:
        response = await broken_client.get(
            URL, headers={**auth("tok-a"), "X-Correlation-ID": "trace-500"}
        )

    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "secret internal detail" not in response.text
    assert response.headers["x-correlation-id"] == "trace-500"
