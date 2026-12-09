from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.infrastructure.observability.correlation_context import (
    correlation_id_context,
)
from app.presentation.middleware.correlation_id import (
    CorrelationIdMiddleware,
)


def create_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/test")
    def test_endpoint():
        return {
            "correlation_id": correlation_id_context.get(),
        }

    return app


def test_generates_correlation_id_when_header_is_missing():
    client = TestClient(create_test_app())

    response = client.get("/test")

    assert response.status_code == 200

    correlation_id = response.headers["X-Correlation-ID"]
    UUID(correlation_id)

    assert response.json()["correlation_id"] == correlation_id


def test_preserves_valid_incoming_correlation_id():
    client = TestClient(create_test_app())
    correlation_id = "a2f6d8b0-7c31-4e95-9a12-3b4c5d6e7f80"

    response = client.get(
        "/test",
        headers={"X-Correlation-ID": correlation_id},
    )

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == correlation_id
    assert response.json()["correlation_id"] == correlation_id


def test_generates_correlation_id_when_header_is_blank():
    client = TestClient(create_test_app())

    response = client.get(
        "/test",
        headers={"X-Correlation-ID": "   "},
    )

    assert response.status_code == 200

    correlation_id = response.headers["X-Correlation-ID"]
    UUID(correlation_id)

    assert response.json()["correlation_id"] == correlation_id


def test_correlation_context_is_reset_after_request():
    client = TestClient(create_test_app())

    client.get("/test")

    assert correlation_id_context.get() is None

def test_generates_correlation_id_when_incoming_header_is_invalid():
    client = TestClient(create_test_app())

    response = client.get(
        "/test",
        headers={"X-Correlation-ID": "not-a-valid-uuid"},
    )

    assert response.status_code == 200

    correlation_id = response.headers["X-Correlation-ID"]
    UUID(correlation_id)

    assert response.json()["correlation_id"] == correlation_id