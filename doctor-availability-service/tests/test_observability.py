"""Same test in every service (copied as tests/test_observability.py): checks app/observability.py."""
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.observability import correlation_id_var, install


def make_app() -> FastAPI:
    app = FastAPI()
    install(app, "test-service", "0.0.0")

    @app.get("/things/{thing_id}")
    def thing(thing_id: str) -> dict:
        logging.getLogger("test").info("thing %s", thing_id)
        return {"id": thing_id, "cid": correlation_id_var.get()}

    return app


def test_correlation_id_is_kept_or_created():
    client = TestClient(make_app())
    kept = client.get("/things/1", headers={"X-Correlation-ID": "req-123"})
    assert kept.headers["x-correlation-id"] == "req-123" and kept.json()["cid"] == "req-123"
    created = client.get("/things/1", headers={"X-Correlation-ID": "bad id"})
    assert created.headers["x-correlation-id"] != "bad id" and len(created.headers["x-correlation-id"]) == 36


def test_metrics_use_the_route_template():
    client = TestClient(make_app())
    client.get("/things/42")
    text = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/things/{thing_id}",status="200"}' in text
    assert 'service_info{service="test-service",version="0.0.0"} 1.0' in text
    assert "/metrics" not in text.split("http_requests_total", 1)[1].split("\n# ", 1)[0]
