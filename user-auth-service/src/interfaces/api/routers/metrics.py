"""Prometheus metrics endpoint and HTTP request collector."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

from fastapi import APIRouter, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request

router = APIRouter(tags=["observability"])

_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


@dataclass
class _HttpStats:
    count: int = 0
    errors_5xx: int = 0
    total_duration_seconds: float = 0.0


class MetricsRegistry:
    """In-process HTTP metrics collector formatted for Prometheus scraping."""

    def __init__(self) -> None:
        self._http: dict[tuple[str, str, int], _HttpStats] = defaultdict(_HttpStats)

    def record_http_request(
        self,
        *,
        method: str,
        path_template: str,
        status_code: int,
        duration_seconds: float,
    ) -> None:
        stats = self._http[(method.upper(), path_template, status_code)]
        stats.count += 1
        stats.total_duration_seconds += max(duration_seconds, 0.0)
        if status_code >= 500:
            stats.errors_5xx += 1

    def render_prometheus(self) -> str:
        lines: list[str] = [
            "# HELP clinilink_ms1_http_requests_total Total HTTP requests processed by MS1.",
            "# TYPE clinilink_ms1_http_requests_total counter",
        ]
        for (method, path, status), stats in sorted(self._http.items()):
            labels = f'method="{method}",path="{path}",status="{status}"'
            lines.append(f"clinilink_ms1_http_requests_total{{{labels}}} {stats.count}")

        lines.extend(
            [
                "# HELP clinilink_ms1_http_request_duration_seconds_sum "
                "Cumulative HTTP request duration in seconds.",
                "# TYPE clinilink_ms1_http_request_duration_seconds_sum counter",
            ]
        )
        for (method, path, status), stats in sorted(self._http.items()):
            labels = f'method="{method}",path="{path}",status="{status}"'
            lines.append(
                f"clinilink_ms1_http_request_duration_seconds_sum{{{labels}}} "
                f"{stats.total_duration_seconds:.6f}"
            )

        lines.extend(
            [
                "# HELP clinilink_ms1_http_5xx_responses_total Total HTTP 5xx error responses.",
                "# TYPE clinilink_ms1_http_5xx_responses_total counter",
            ]
        )
        for (method, path, status), stats in sorted(self._http.items()):
            if status >= 500:
                labels = f'method="{method}",path="{path}",status="{status}"'
                lines.append(
                    f"clinilink_ms1_http_5xx_responses_total{{{labels}}} {stats.errors_5xx}"
                )

        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()


class HttpMetricsMiddleware(BaseHTTPMiddleware):
    """Records HTTP request count, status code, and duration."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path_label = getattr(route, "path", request.url.path)
            elapsed = time.perf_counter() - start
            metrics_registry.record_http_request(
                method=request.method,
                path_template=str(path_label),
                status_code=status_code,
                duration_seconds=elapsed,
            )


@router.get("/metrics", include_in_schema=False)
async def get_metrics() -> Response:
    return Response(content=metrics_registry.render_prometheus(), media_type=_CONTENT_TYPE)