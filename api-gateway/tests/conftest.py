"""Test fixtures: an RSA key pair standing in for Keycloak, and a fake network (httpx
MockTransport) that serves the JWKS and answers for the upstream services."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.config import Settings
from app.main import create_app

ISSUER = "http://localhost:8080/realms/clinilink"
AUDIENCE = "clinilink-api"
JWKS_URL = "http://keycloak:8080/realms/clinilink/protocol/openid-connect/certs"
KID = "test-key"


def new_private_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return new_private_key()


@pytest.fixture(scope="session")
def jwks_document(signing_key: rsa.RSAPrivateKey) -> dict[str, Any]:
    jwk = json.loads(RSAAlgorithm.to_jwk(signing_key.public_key()))
    jwk.update(kid=KID, use="sig", alg="RS256")
    return {"keys": [jwk]}


TokenFactory = Callable[..., str]


@pytest.fixture
def make_token(signing_key: rsa.RSAPrivateKey) -> TokenFactory:
    """A signed access token. Keyword arguments override claims; ``None`` removes a claim."""

    def _make(*, key: rsa.RSAPrivateKey | None = None, kid: str = KID, **overrides: Any) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": str(uuid4()),
            "iat": now,
            "exp": now + 300,
        }
        claims.update(overrides)
        claims = {name: value for name, value in claims.items() if value is not None}
        return jwt.encode(claims, key or signing_key, algorithm="RS256", headers={"kid": kid})

    return _make


def echo(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "path": request.url.path,
            "query": request.url.query.decode(),
            "body": request.content.decode(),
        },
    )


class FakeNetwork:
    """Serves the JWKS, records every upstream request and answers with ``responder``."""

    def __init__(self, jwks: dict[str, Any]) -> None:
        self.jwks = jwks
        self.jwks_available = True
        self.jwks_fetches = 0
        self.requests: list[httpx.Request] = []
        self.responder: Callable[[httpx.Request], httpx.Response] = echo

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == JWKS_URL:
            self.jwks_fetches += 1
            if not self.jwks_available:
                raise httpx.ConnectError("keycloak down", request=request)
            return httpx.Response(200, json=self.jwks)
        self.requests.append(request)
        return self.responder(request)


@pytest.fixture
def network(jwks_document: dict[str, Any]) -> FakeNetwork:
    return FakeNetwork(jwks_document)


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "keycloak_issuer": ISSUER,
        "keycloak_jwks_url": JWKS_URL,
        "jwt_audience": AUDIENCE,
        "upstream_retry_backoff_seconds": 0.0,
        "rate_limit_requests": 1000,
        "cors_allowed_origins": "",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


ClientFactory = Callable[..., Awaitable[httpx.AsyncClient]]


@pytest.fixture
async def make_client(network: FakeNetwork) -> AsyncIterator[ClientFactory]:
    """An HTTP client talking to a gateway built with the given setting overrides."""
    clients: list[httpx.AsyncClient] = []

    async def _make(**overrides: Any) -> httpx.AsyncClient:
        app = create_app(make_settings(**overrides), transport=httpx.MockTransport(network))
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://gateway"
        )
        clients.append(client)
        return client

    yield _make
    for client in clients:
        await client.aclose()


@pytest.fixture
async def client(make_client: ClientFactory) -> httpx.AsyncClient:
    return await make_client()


def assert_problem(response: httpx.Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == status
    assert body["code"] == code
    assert body["type"] == f"https://clinilink.com/errors/{code.lower().replace('_', '-')}"
    assert body["title"]
    assert body["detail"]
    assert body["instance"] == response.request.url.path
    assert body["correlation_id"] == response.headers["x-correlation-id"]
    return body
