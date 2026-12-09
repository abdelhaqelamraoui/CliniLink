"""WebSocket proxying against a real (local) WebSocket server standing in for MS4."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from starlette.testclient import TestClient, WebSocketDenialResponse
from websockets.sync.server import ServerConnection, serve

from app.main import create_app
from tests.conftest import FakeNetwork, TokenFactory, make_settings


class QueueServer:
    """Sends a snapshot on connect, then echoes every message."""

    def __init__(self) -> None:
        self.requests: list[Any] = []
        self._server = serve(self._handle, "127.0.0.1", 0)
        self.port = self._server.socket.getsockname()[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def _handle(self, connection: ServerConnection) -> None:
        self.requests.append(connection.request)
        connection.send('{"queue": "snapshot"}')
        for message in connection:
            connection.send(f"echo:{message}")

    def __enter__(self) -> QueueServer:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._thread.join(timeout=5)


@pytest.fixture
def queue_server() -> Iterator[QueueServer]:
    with QueueServer() as server:
        yield server


def refused(client: TestClient, path: str) -> WebSocketDenialResponse:
    """The denial response of a WebSocket handshake the gateway refuses."""
    with pytest.raises(WebSocketDenialResponse) as denied, client.websocket_connect(path):
        pass
    return denied.value


def gateway(network: FakeNetwork, queue_url: str) -> TestClient:
    app = create_app(
        make_settings(queue_resource_service_url=queue_url),
        transport=httpx.MockTransport(network),
    )
    return TestClient(app)


def test_live_queue_is_relayed_both_ways(
    network: FakeNetwork, queue_server: QueueServer, make_token: TokenFactory
) -> None:
    user_id = "0b9c2f4e-1d7a-4c3b-9e8f-5a6b7c8d9e0f"
    token = make_token(sub=user_id, realm_access={"roles": ["DOCTOR"]})
    client = gateway(network, f"http://127.0.0.1:{queue_server.port}/api/v1")
    with client.websocket_connect(
        f"/api/v1/ws/queues/doctors/42?date=2026-12-01&access_token={token}",
        headers={"X-Correlation-ID": "ws-123", "X-User-Id": "forged"},
    ) as websocket:
        assert websocket.receive_text() == '{"queue": "snapshot"}'
        websocket.send_text("ping")
        assert websocket.receive_text() == "echo:ping"

    request = queue_server.requests[0]
    assert request.path == "/api/v1/ws/queues/doctors/42?date=2026-12-01"  # token not in the URL
    assert request.headers["Authorization"] == f"Bearer {token}"
    assert request.headers["X-Correlation-ID"] == "ws-123"
    assert request.headers["X-User-Id"] == user_id
    assert request.headers["X-User-Roles"] == "DOCTOR"


def test_public_live_queue_needs_no_token(network: FakeNetwork, queue_server: QueueServer) -> None:
    client = gateway(network, f"http://127.0.0.1:{queue_server.port}/api/v1")
    with client.websocket_connect(
        "/api/v1/ws/queues/resources/7", headers={"X-User-Id": "forged"}
    ) as websocket:
        assert websocket.receive_text() == '{"queue": "snapshot"}'
    assert "Authorization" not in queue_server.requests[0].headers
    assert "X-User-Id" not in queue_server.requests[0].headers


def test_unknown_websocket_route_is_refused_with_404(network: FakeNetwork) -> None:
    client = gateway(network, "http://127.0.0.1:1/api/v1")
    denied = refused(client, "/api/v1/ws/unknown")
    assert denied.status_code == 404
    assert denied.json()["code"] == "NOT_FOUND"


def test_protected_websocket_route_without_token_is_refused_with_401(
    network: FakeNetwork,
) -> None:
    client = gateway(network, "http://127.0.0.1:1/api/v1")
    denied = refused(client, "/api/v1/ws/queues/me")
    assert denied.status_code == 401
    assert denied.json()["code"] == "UNAUTHENTICATED"


def test_unreachable_queue_service_is_refused_with_503(network: FakeNetwork) -> None:
    client = gateway(network, "http://queue-resource-service.invalid/api/v1")
    denied = refused(client, "/api/v1/ws/queues/doctors/42")
    assert denied.status_code == 503
    body = denied.json()
    assert body["code"] == "SERVICE_UNAVAILABLE"
    assert body["correlation_id"] == denied.headers["x-correlation-id"]
