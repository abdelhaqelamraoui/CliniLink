"""X-Correlation-ID handling (pure ASGI, so it also wraps error responses and WebSockets).

The incoming X-Correlation-ID is kept when it looks sane; otherwise a UUID v4 is generated. The id
is stored on the request state, exposed to logging, forwarded upstream and returned to the client.
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADER_NAME = "X-Correlation-ID"
_VALID = re.compile(r"[A-Za-z0-9._:\-]{1,64}")

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")


def correlation_id_of(connection: HTTPConnection) -> str:
    value = getattr(connection.state, "correlation_id", None)
    return str(value) if value else str(uuid4())


class CorrelationIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self._app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(HEADER_NAME)
        correlation_id = incoming if incoming and _VALID.fullmatch(incoming) else str(uuid4())
        scope.setdefault("state", {})["correlation_id"] = correlation_id
        token = correlation_id_var.set(correlation_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] in ("http.response.start", "websocket.http.response.start"):
                MutableHeaders(scope=message)[HEADER_NAME] = correlation_id
            elif message["type"] == "websocket.accept":
                headers = list(message.get("headers") or [])
                headers.append((HEADER_NAME.lower().encode(), correlation_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self._app(scope, receive, send_with_header)
        finally:
            correlation_id_var.reset(token)
