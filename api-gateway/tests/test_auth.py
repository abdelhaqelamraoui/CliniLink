import asyncio
import time

import httpx

from tests.conftest import (
    ClientFactory,
    FakeNetwork,
    TokenFactory,
    assert_problem,
    new_private_key,
)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_protected_route_without_token_is_401(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    response = await client.get("/api/v1/appointments/42")
    assert_problem(response, 401, "UNAUTHENTICATED")
    assert response.headers["www-authenticate"].startswith("Bearer")
    assert network.requests == []


async def test_valid_token_is_forwarded(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    token = make_token()
    response = await client.get("/api/v1/appointments/42", headers=bearer(token))
    assert response.status_code == 200
    assert network.requests[0].headers["authorization"] == f"Bearer {token}"


async def test_expired_token_is_401(client: httpx.AsyncClient, make_token: TokenFactory) -> None:
    token = make_token(exp=int(time.time()) - 60)
    response = await client.get("/api/v1/users/me", headers=bearer(token))
    body = assert_problem(response, 401, "UNAUTHENTICATED")
    assert "expired" in body["detail"]


async def test_wrong_audience_issuer_or_signature_is_401(
    client: httpx.AsyncClient, make_token: TokenFactory
) -> None:
    for token in (
        make_token(aud="another-client"),
        make_token(iss="http://evil.example/realms/clinilink"),
        make_token(key=new_private_key()),
        make_token(sub=None),
        make_token(exp=None),
        make_token(kid="unknown-key"),
        "not-a-jwt",
    ):
        response = await client.get("/api/v1/users/me", headers=bearer(token))
        assert_problem(response, 401, "UNAUTHENTICATED")


async def test_non_bearer_authorization_is_401(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/users/me", headers={"Authorization": "Basic dXNlcjpwdw=="})
    assert_problem(response, 401, "UNAUTHENTICATED")


async def test_public_route_needs_no_token(client: httpx.AsyncClient, network: FakeNetwork) -> None:
    response = await client.get("/api/v1/doctors?specialty=cardiology")
    assert response.status_code == 200
    assert response.json()["query"] == "specialty=cardiology"
    assert "authorization" not in network.requests[0].headers


async def test_public_route_ignores_and_drops_a_bad_token(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    token = make_token(exp=int(time.time()) - 60)
    response = await client.get("/api/v1/doctors/42/availability", headers=bearer(token))
    assert response.status_code == 200
    assert "authorization" not in network.requests[0].headers


async def test_public_route_forwards_a_valid_token(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    token = make_token()
    response = await client.get("/api/v1/doctors/42", headers=bearer(token))
    assert response.status_code == 200
    assert network.requests[0].headers["authorization"] == f"Bearer {token}"


async def test_own_doctor_data_is_not_public(client: httpx.AsyncClient) -> None:
    for path in ("/api/v1/doctors/me/appointments", "/api/v1/doctors/me"):
        assert_problem(await client.get(path), 401, "UNAUTHENTICATED")
    response = await client.put("/api/v1/doctors/me/availability", json=[])
    assert_problem(response, 401, "UNAUTHENTICATED")


async def test_unreachable_keycloak_is_503(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    network.jwks_available = False
    response = await client.get("/api/v1/users/me", headers=bearer(make_token()))
    assert_problem(response, 503, "IDENTITY_PROVIDER_UNAVAILABLE")


async def test_jwks_is_cached(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    for _ in range(3):
        response = await client.get("/api/v1/users/me", headers=bearer(make_token()))
        assert response.status_code == 200
    assert network.jwks_fetches == 1


async def test_cached_keys_survive_a_keycloak_outage(
    make_client: ClientFactory, network: FakeNetwork, make_token: TokenFactory
) -> None:
    client = await make_client(jwks_cache_seconds=1)
    assert (await client.get("/api/v1/users/me", headers=bearer(make_token()))).status_code == 200
    network.jwks_available = False
    await asyncio.sleep(1.1)
    assert (await client.get("/api/v1/users/me", headers=bearer(make_token()))).status_code == 200


async def test_readiness_follows_the_jwks(client: httpx.AsyncClient, network: FakeNetwork) -> None:
    network.jwks_available = False
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["jwks"] == "down"

    network.jwks_available = True
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"jwks": "up"}}


async def test_liveness(client: httpx.AsyncClient) -> None:
    for path in ("/health", "/health/live"):
        response = await client.get(path)
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}
