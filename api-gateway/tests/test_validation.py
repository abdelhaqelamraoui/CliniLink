import json

import httpx

from tests.conftest import ClientFactory, FakeNetwork, TokenFactory, assert_problem


async def authed(make_client: ClientFactory, make_token: TokenFactory, **overrides: object):
    client = await make_client(**overrides)
    client.headers["Authorization"] = f"Bearer {make_token()}"
    return client


async def test_json_body_is_forwarded_unchanged(
    make_client: ClientFactory, make_token: TokenFactory, network: FakeNetwork
) -> None:
    client = await authed(make_client, make_token)
    payload = {"doctor_id": "d7b1a234-5678-4321-9abc-def012345678", "start_time": "10:00"}
    response = await client.post(
        "/api/v1/appointments", json=payload, headers={"Idempotency-Key": "k-1"}
    )
    assert response.status_code == 200
    forwarded = network.requests[0]
    assert json.loads(forwarded.content) == payload
    assert forwarded.headers["idempotency-key"] == "k-1"


async def test_body_over_the_limit_is_413(
    make_client: ClientFactory, make_token: TokenFactory, network: FakeNetwork
) -> None:
    client = await authed(make_client, make_token, max_request_body_bytes=64)
    response = await client.post("/api/v1/reports", json={"diagnosis": "x" * 200})
    assert_problem(response, 413, "PAYLOAD_TOO_LARGE")
    assert network.requests == []


async def test_non_json_body_is_415(make_client: ClientFactory, make_token: TokenFactory) -> None:
    client = await authed(make_client, make_token)
    response = await client.post(
        "/api/v1/reports", content=b"diagnosis=x", headers={"Content-Type": "text/plain"}
    )
    assert_problem(response, 415, "UNSUPPORTED_MEDIA_TYPE")


async def test_malformed_json_is_400(make_client: ClientFactory, make_token: TokenFactory) -> None:
    client = await authed(make_client, make_token)
    response = await client.post(
        "/api/v1/reports", content=b'{"diagnosis": ', headers={"Content-Type": "application/json"}
    )
    assert_problem(response, 400, "VALIDATION_FAILED")


async def test_empty_body_and_json_variants_are_accepted(
    make_client: ClientFactory, make_token: TokenFactory
) -> None:
    client = await authed(make_client, make_token)
    assert (await client.post("/api/v1/appointments/42/complete")).status_code == 200
    response = await client.patch(
        "/api/v1/queues/1/entries/2",
        content=b'{"status": "CALLED"}',
        headers={"Content-Type": "application/merge-patch+json; charset=utf-8"},
    )
    assert response.status_code == 200


async def test_validation_runs_after_authentication(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/reports", content=b"oops", headers={"Content-Type": "text/plain"}
    )
    assert_problem(response, 401, "UNAUTHENTICATED")
