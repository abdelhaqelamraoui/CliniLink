import uuid

import httpx
import pytest

from tests.conftest import FakeNetwork, TokenFactory, assert_problem


@pytest.fixture
def auth(make_token: TokenFactory) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token()}"}


def refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


def time_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("read timeout", request=request)


def break_protocol(request: httpx.Request) -> httpx.Response:
    raise httpx.RemoteProtocolError("garbage", request=request)


async def test_correlation_id_is_kept_and_forwarded(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    response = await client.get("/api/v1/doctors", headers={"X-Correlation-ID": "req-123"})
    assert response.headers["x-correlation-id"] == "req-123"
    assert network.requests[0].headers["x-correlation-id"] == "req-123"


async def test_correlation_id_is_generated_when_missing_or_invalid(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    for headers in ({}, {"X-Correlation-ID": "bad id with spaces"}):
        response = await client.get("/api/v1/doctors", headers=headers)
        generated = response.headers["x-correlation-id"]
        assert uuid.UUID(generated).version == 4
        assert network.requests[-1].headers["x-correlation-id"] == generated


async def test_forwarded_headers(client: httpx.AsyncClient, network: FakeNetwork) -> None:
    await client.get(
        "/api/v1/doctors", headers={"Proxy-Authorization": "Basic eA==", "TE": "trailers"}
    )
    forwarded = network.requests[0]
    assert forwarded.headers["x-forwarded-for"] == "127.0.0.1"
    assert forwarded.headers["x-forwarded-host"] == "gateway"
    assert forwarded.headers["host"] == "doctor-availability-service:8000"
    assert "proxy-authorization" not in forwarded.headers  # hop-by-hop: never forwarded
    assert "te" not in forwarded.headers


async def test_identity_headers_come_from_the_token(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    user_id = str(uuid.uuid4())
    token = make_token(sub=user_id, realm_access={"roles": ["STAFF", "PATIENT", "bad,role", 7]})
    await client.get(
        "/api/v1/notifications",
        headers={
            "Authorization": f"Bearer {token}",
            "X-User-Id": str(uuid.uuid4()),
            "X-User-Roles": "SUPER_ADMIN",
        },
    )
    forwarded = network.requests[0]
    assert forwarded.headers.get_list("x-user-id") == [user_id]
    assert forwarded.headers.get_list("x-user-roles") == ["PATIENT,STAFF"]


async def test_identity_headers_without_roles_claim(
    client: httpx.AsyncClient, network: FakeNetwork, make_token: TokenFactory
) -> None:
    token = make_token()
    await client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {token}"})
    assert network.requests[0].headers["x-user-roles"] == ""


async def test_client_identity_headers_are_dropped_for_anonymous_callers(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    await client.get(
        "/api/v1/doctors",
        headers={"X-User-Id": str(uuid.uuid4()), "X-User-Roles": "ADMIN"},
    )
    forwarded = network.requests[0]
    assert "x-user-id" not in forwarded.headers
    assert "x-user-roles" not in forwarded.headers


async def test_bad_token_on_public_route_sets_no_identity(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    await client.get(
        "/api/v1/doctors",
        headers={"Authorization": "Bearer not-a-jwt", "X-User-Id": str(uuid.uuid4())},
    )
    forwarded = network.requests[0]
    assert "authorization" not in forwarded.headers
    assert "x-user-id" not in forwarded.headers


async def test_unknown_route_is_404(client: httpx.AsyncClient) -> None:
    assert_problem(await client.get("/api/v1/unknown"), 404, "NOT_FOUND")
    assert_problem(await client.get("/elsewhere"), 404, "NOT_FOUND")


async def test_unreachable_service_is_503_after_retries_for_reads(
    client: httpx.AsyncClient, network: FakeNetwork, auth: dict[str, str]
) -> None:
    network.responder = refuse
    response = await client.get("/api/v1/appointments/42", headers=auth)
    body = assert_problem(response, 503, "SERVICE_UNAVAILABLE")
    assert "appointment-service" in body["detail"]
    assert len(network.requests) == 3  # first try + 2 retries


async def test_writes_are_never_retried(
    client: httpx.AsyncClient, network: FakeNetwork, auth: dict[str, str]
) -> None:
    network.responder = refuse
    response = await client.post("/api/v1/appointments", json={}, headers=auth)
    assert_problem(response, 503, "SERVICE_UNAVAILABLE")
    assert len(network.requests) == 1


async def test_slow_service_is_504(
    client: httpx.AsyncClient, network: FakeNetwork, auth: dict[str, str]
) -> None:
    network.responder = time_out
    assert_problem(await client.get("/api/v1/reports/1", headers=auth), 504, "GATEWAY_TIMEOUT")


async def test_broken_response_is_502(
    client: httpx.AsyncClient, network: FakeNetwork, auth: dict[str, str]
) -> None:
    network.responder = break_protocol
    assert_problem(await client.get("/api/v1/reports/1", headers=auth), 502, "BAD_GATEWAY")


async def test_temporary_upstream_error_is_retried(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    answers = iter([httpx.Response(503), httpx.Response(200, json={"ok": True})])
    network.responder = lambda request: next(answers)
    response = await client.get("/api/v1/doctors")
    assert response.status_code == 200
    assert len(network.requests) == 2


async def test_service_errors_are_passed_through(
    client: httpx.AsyncClient, network: FakeNetwork, auth: dict[str, str]
) -> None:
    problem = {
        "type": "https://clinilink.com/errors/slot-already-booked",
        "title": "Slot Conflict",
        "status": 409,
        "code": "SLOT_ALREADY_BOOKED",
        "detail": "The requested appointment slot is already reserved.",
    }
    network.responder = lambda request: httpx.Response(
        409, json=problem, headers={"Content-Type": "application/problem+json"}
    )
    response = await client.post("/api/v1/appointments", json={}, headers=auth)
    assert response.status_code == 409
    assert response.json() == problem
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["x-correlation-id"]


async def test_service_unavailable_answer_is_returned_after_the_retries(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    network.responder = lambda request: httpx.Response(503, json={"code": "DEPENDENCY_UNAVAILABLE"})
    response = await client.get("/api/v1/doctors")
    assert response.status_code == 503
    assert response.json() == {"code": "DEPENDENCY_UNAVAILABLE"}
    assert len(network.requests) == 3


async def test_redirects_are_returned_to_the_client(
    client: httpx.AsyncClient, network: FakeNetwork
) -> None:
    location = "http://localhost:8080/realms/clinilink/protocol/openid-connect/auth?x=1"
    network.responder = lambda request: httpx.Response(302, headers={"Location": location})
    response = await client.get("/api/v1/auth/login")
    assert response.status_code == 302
    assert response.headers["location"] == location
