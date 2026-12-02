from __future__ import annotations

import httpx
import pytest

from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container
from tests.fakes.auth import FakeTokenValidator

pytestmark = pytest.mark.integration


async def test_liveness_endpoints(client: httpx.AsyncClient) -> None:
    for path in ("/health", "/health/live"):
        response = await client.get(path)
        assert (response.status_code, response.json()) == (200, {"status": "healthy"})
        assert "x-correlation-id" in response.headers


async def test_readiness_is_up_with_a_working_database(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "up"}}


async def test_readiness_fails_when_the_database_fails() -> None:
    def never_called() -> None:
        raise AssertionError("not used")

    async def broken_database() -> None:
        raise ConnectionError("database down")

    container = Container(never_called, FakeTokenValidator(), broken_database)  # type: ignore[arg-type]
    app = create_app(container)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http_client:
        response = await http_client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "down"}}


async def test_openapi_describes_the_profile_endpoints_and_bearer_auth(
    client: httpx.AsyncClient,
) -> None:
    spec = (await client.get("/openapi.json")).json()
    operations = spec["paths"]["/api/v1/users/me"]
    assert set(operations) == {"get", "post", "put"}
    assert spec["components"]["securitySchemes"]["KeycloakBearer"]["scheme"] == "bearer"
    assert {"ProblemDetails", "UserProfileResponse"} <= set(spec["components"]["schemas"])


async def test_swagger_ui_is_served(client: httpx.AsyncClient) -> None:
    response = await client.get("/docs")
    assert response.status_code == 200
    assert "swagger" in response.text.lower()
