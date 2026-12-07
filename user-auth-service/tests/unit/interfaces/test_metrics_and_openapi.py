"""Unit tests for Prometheus /metrics endpoint, correlation IDs, and OpenAPI export."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from scripts.export_openapi import main as export_openapi_main
from src.interfaces.api.app import create_app
from src.interfaces.api.dependencies import Container


@pytest.mark.asyncio
async def test_metrics_endpoint_tracks_http_requests_and_correlation_id() -> None:
    app = create_app(container=MagicMock(spec=Container))
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health/live", headers={"X-Correlation-ID": "corr-metrics-1"})
        assert resp.status_code == 200
        assert resp.headers["X-Correlation-ID"] == "corr-metrics-1"

        metrics_resp = await client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "clinilink_ms1_http_requests_total" in metrics_resp.text
        assert "/health/live" in metrics_resp.text


def test_export_openapi_writes_valid_schema(tmp_path: Path) -> None:
    out_file = tmp_path / "openapi.json"
    exit_code = export_openapi_main(["--output", str(out_file)])
    assert exit_code == 0
    assert out_file.exists()
    content = out_file.read_text(encoding="utf-8")
    assert '"openapi"' in content
    assert "/health/live" in content