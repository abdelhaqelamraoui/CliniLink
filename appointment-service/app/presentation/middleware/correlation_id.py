from uuid import UUID, uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.infrastructure.observability.correlation_context import (
    correlation_id_context,
)


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Attach a valid correlation ID to each incoming request."""

    async def dispatch(
        self,
        request: Request,
        call_next,
    ) -> Response:
        incoming_id = request.headers.get("X-Correlation-ID")

        try:
            correlation_id = str(UUID(incoming_id.strip()))
            if not incoming_id or not incoming_id.strip():
                raise ValueError
        except (ValueError, AttributeError):
            correlation_id = str(uuid4())

        token = correlation_id_context.set(correlation_id)

        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            correlation_id_context.reset(token)