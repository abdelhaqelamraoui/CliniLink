"""The catch-all /api/v1 route: resolve the service, then forward the request."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Request
from starlette.responses import Response

from app.correlation import correlation_id_of
from app.problems import GatewayError
from app.proxy import UpstreamClient
from app.routing import API_PREFIX, resolve_service

logger = logging.getLogger("app.access")

router = APIRouter()

PROXIED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


@router.api_route(f"{API_PREFIX}/{{path:path}}", methods=PROXIED_METHODS, include_in_schema=False)
async def proxy(request: Request, path: str) -> Response:
    public_path = f"/{path}"
    service = resolve_service(public_path)
    if service is None:
        raise GatewayError(404, "NOT_FOUND", "No route matches this path.")

    upstream: UpstreamClient = request.app.state.upstream
    started = time.perf_counter()
    status = 500
    try:
        response = await upstream.forward(
            request,
            service=service,
            path=public_path,
            body=await request.body(),
            correlation_id=correlation_id_of(request),
        )
        status = response.status_code
        return response
    except GatewayError as error:
        status = error.status
        raise
    finally:
        logger.info(
            "%s %s -> %s %d",
            request.method,
            request.url.path,
            service,
            status,
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "service": str(service),
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                }
            },
        )
