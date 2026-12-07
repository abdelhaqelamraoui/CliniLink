from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx

from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container
from tests.fakes.auth import FakeTokenValidator


def _build_test_app(check_database: Any) -> httpx.AsyncClient:
    def unused_uow() -> Any:
        raise AssertionError("uow_factory should not be called by health endpoints")

    container = Container(
        uow_factory=unused_uow,
        token_validator=FakeTokenValidator(),
        check_database=check_database,
    )
    app = create_app(container)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_liveness_endpoints_return_healthy() -> None:
    async def ok_db() -> None:
        return None

    async with _build_test_app(ok_db) as client:
        for path in ("/health", "/health/live"):
            response = await client.get(path)
            assert response.status_code == 200
            assert response.json() == {"status": "healthy"}
            assert "x-correlation-id" in response.headers


async def test_readiness_returns_200_when_database_check_succeeds() -> None:
    async def ok_db() -> None:
        return None

    async with _build_test_app(ok_db) as client:
        response = await client.get("/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "checks": {"database": "up"}}


async def test_readiness_returns_503_when_database_check_fails_or_times_out() -> None:
    async def failing_db() -> None:
        raise RuntimeError("db unavailable")

    async def slow_db() -> None:
        await asyncio.sleep(5.0)

    failing_checker: Callable[[], Any]
    for failing_checker in (failing_db, slow_db):
        async with _build_test_app(failing_checker) as client:
            response = await client.get("/health/ready")
            assert response.status_code == 503
            assert response.json() == {"status": "unavailable", "checks": {"database": "down"}}
