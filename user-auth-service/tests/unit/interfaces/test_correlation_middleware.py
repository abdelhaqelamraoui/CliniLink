from __future__ import annotations

import httpx
from fastapi import FastAPI, Request

from src.interfaces.api.middleware import CorrelationIdMiddleware


def make_client() -> httpx.AsyncClient:
    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/echo")
    async def echo(request: Request) -> dict[str, str]:
        return {"seen": str(request.state.correlation_id)}

    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_a_valid_incoming_id_is_kept_and_echoed() -> None:
    async with make_client() as client:
        response = await client.get("/echo", headers={"X-Correlation-ID": "client-id.123:abc"})
    assert response.headers["X-Correlation-ID"] == "client-id.123:abc"
    assert response.json() == {"seen": "client-id.123:abc"}


async def test_a_missing_id_is_generated() -> None:
    async with make_client() as client:
        response = await client.get("/echo")
    generated = response.headers["X-Correlation-ID"]
    assert len(generated) == 36
    assert response.json() == {"seen": generated}


async def test_an_invalid_id_is_replaced() -> None:
    async with make_client() as client:
        response = await client.get("/echo", headers={"X-Correlation-ID": "bad id with spaces!"})
    assert response.headers["X-Correlation-ID"] != "bad id with spaces!"
    assert len(response.headers["X-Correlation-ID"]) == 36


async def test_an_overlong_id_is_replaced() -> None:
    async with make_client() as client:
        response = await client.get("/echo", headers={"X-Correlation-ID": "a" * 65})
    assert len(response.headers["X-Correlation-ID"]) == 36
