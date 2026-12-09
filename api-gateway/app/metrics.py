"""Prometheus metrics of the gateway, served at GET /metrics (not proxied, not in /api/v1).

- gateway_requests_total{method,service,status}: every request the gateway answered, by the
  service it was routed to ("none" when no route matched). status 502/503/504 = the service failed.
- gateway_request_duration_seconds{method,service}: end-to-end time seen by the gateway (p95 per
  user journey, report section 10).
- gateway_rate_limited_total: requests refused with 429.
WebSocket upgrades count with method "WS" (status 101 when accepted).
"""

from __future__ import annotations

from fastapi import APIRouter
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)

REQUESTS = Counter("gateway_requests_total", "Requests answered by the gateway", ["method", "service", "status"])
LATENCY = Histogram(
    "gateway_request_duration_seconds", "Request duration seen by the gateway", ["method", "service"],
    buckets=LATENCY_BUCKETS,
)
RATE_LIMITED = Counter("gateway_rate_limited_total", "Requests refused with 429 RATE_LIMITED")


def observe(method: str, service: str | None, status: int, seconds: float) -> None:
    label = service or "none"
    REQUESTS.labels(method, label, str(status)).inc()
    LATENCY.labels(method, label).observe(seconds)
    if status == 429:
        RATE_LIMITED.inc()


router = APIRouter(tags=["health"])


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
