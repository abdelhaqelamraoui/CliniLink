"""Prometheus metrics and correlation IDs for a CliniLink FastAPI service.

Each service keeps its own copy as app/observability.py (services are built and deployed
separately and share no code at run time); the reference copy is
shared/observability/observability.py. Keep them identical (tests/test_observability.py is the
same in every service too).

- GET /metrics (Prometheus text format, not in the OpenAPI document):
  http_requests_total{method,route,status} and http_request_duration_seconds{method,route}, where
  `route` is the route template (/api/v1/appointments/{appointment_id}), so label values stay
  bounded; plus service_info{service,version}.
- X-Correlation-ID: taken from the request (the API gateway always sends one) or created, echoed
  in the response, and written in every log line as [correlation-id] ("-" outside a request).
"""
import contextvars
import logging
import re
import time
import uuid

from fastapi import FastAPI
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, Info, generate_latest
from starlette.responses import Response

correlation_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("correlation_id", default="-")

_HEADER = b"x-correlation-id"
_VALID = re.compile(r"[A-Za-z0-9._:\-]{1,128}")
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)

SERVICE_INFO = Info("service", "Service name and version")
HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request duration", ["method", "route"], buckets=LATENCY_BUCKETS
)


class CorrelationIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get()
        return True


def setup_logging(level: int | str = logging.INFO) -> None:
    """One stream handler on the root logger: time, level, logger, [correlation id], message."""
    handler = logging.StreamHandler()
    handler.addFilter(CorrelationIdFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(correlation_id)s]: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)


class ObservabilityMiddleware:
    """Pure ASGI (no BaseHTTPMiddleware): streams responses untouched, ignores WebSockets."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        sent = dict(scope.get("headers") or []).get(_HEADER, b"").decode("latin-1")
        cid = sent if _VALID.fullmatch(sent) else str(uuid.uuid4())
        token = correlation_id_var.set(cid)
        status = 500
        start = time.perf_counter()

        async def send_with_id(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != _HEADER]
                message = {**message, "headers": [*headers, (_HEADER, cid.encode("latin-1"))]}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            if scope.get("path") != "/metrics":
                route = getattr(scope.get("route"), "path", "unmatched")
                HTTP_REQUESTS.labels(scope["method"], route, str(status)).inc()
                HTTP_LATENCY.labels(scope["method"], route).observe(time.perf_counter() - start)
            correlation_id_var.reset(token)


def install(app: FastAPI, service: str, version: str) -> None:
    """Adds the middleware and GET /metrics to the app."""
    SERVICE_INFO.info({"service": service, "version": version})
    app.add_middleware(ObservabilityMiddleware)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
