"""The catch-all /api/v1 route.

Every request goes through the same steps, in order:
1. route: which service handles the path (404 when none);
2. authentication: JWT check, unless the route is public (401);
3. rate limit: per token subject, or per client IP when anonymous (429);
4. request validation: body size, JSON content type, well-formed JSON (413 / 415 / 400);
5. forward to the service (its answer, or 502 / 503 / 504).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Request
from starlette.requests import HTTPConnection
from starlette.responses import Response

from app import metrics
from app.auth import TokenValidator, authenticate, is_public
from app.config import Settings
from app.correlation import correlation_id_of
from app.problems import GatewayError
from app.proxy import UpstreamClient, client_ip
from app.ratelimit import RateLimiter
from app.routing import API_PREFIX, Service, resolve_service
from app.validation import read_json_body

logger = logging.getLogger("app.access")

router = APIRouter()

PROXIED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


@dataclass(frozen=True)
class Admission:
    service: Service
    # True when a public route got a token that failed validation: it is not forwarded.
    drop_authorization: bool
    # The validated token's claims; None for an anonymous caller.
    claims: dict[str, Any] | None


async def admit(
    connection: HTTPConnection,
    path: str,
    method: str,
    authorization: str | None,
    *,
    websocket: bool = False,
) -> Admission:
    """Steps 1-3, shared by HTTP and WebSocket requests. Raises GatewayError when refused."""
    service = resolve_service(path)
    if service is None:
        raise GatewayError(404, "NOT_FOUND", "No route matches this path.")

    validator: TokenValidator = connection.app.state.validator
    public = is_public(method, path, websocket=websocket)
    claims = await authenticate(validator, authorization, public=public)

    limiter: RateLimiter | None = connection.app.state.rate_limiter
    if limiter is not None:
        key = f"user:{claims['sub']}" if claims else f"ip:{client_ip(connection)}"
        decision = limiter.hit(key)
        if not decision.allowed:
            raise GatewayError(
                429,
                "RATE_LIMITED",
                f"Too many requests. Retry in {decision.retry_after_seconds} seconds.",
                headers={"Retry-After": str(decision.retry_after_seconds)},
            )

    return Admission(
        service=service,
        drop_authorization=authorization is not None and not claims,
        claims=claims or None,
    )


def log_request(
    connection: HTTPConnection, method: str, service: Service | None, status: int, started: float
) -> None:
    path = connection.url.path  # never the query string: it may carry a token
    duration = time.perf_counter() - started
    # Refused before routing finished (401, 429...): still count it against the service it was for.
    routed = service or resolve_service(path.removeprefix(API_PREFIX))
    metrics.observe(method, str(routed) if routed else None, status, duration)
    logger.info(
        "%s %s -> %s %d",
        method,
        path,
        service or "-",
        status,
        extra={
            "fields": {
                "method": method,
                "path": path,
                "service": str(service) if service else None,
                "status": status,
                "duration_ms": round(duration * 1000, 1),
            }
        },
    )


@router.api_route(f"{API_PREFIX}/{{path:path}}", methods=PROXIED_METHODS, include_in_schema=False)
async def proxy(request: Request, path: str) -> Response:
    settings: Settings = request.app.state.settings
    upstream: UpstreamClient = request.app.state.upstream
    public_path = f"/{path}"
    started = time.perf_counter()
    service: Service | None = None
    status = 500
    try:
        admission = await admit(
            request, public_path, request.method, request.headers.get("authorization")
        )
        service = admission.service
        body = await read_json_body(request, settings.max_request_body_bytes)
        response = await upstream.forward(
            request,
            service=service,
            path=public_path,
            body=body,
            correlation_id=correlation_id_of(request),
            drop_authorization=admission.drop_authorization,
            claims=admission.claims,
        )
        status = response.status_code
        return response
    except GatewayError as error:
        status = error.status
        raise
    finally:
        log_request(request, request.method, service, status, started)
