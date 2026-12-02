"""Correlation-id middleware (pure ASGI, so it also wraps error responses)."""

from __future__ import annotations

import re
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.infrastructure.observability.context import correlation_id_var

HEADER_NAME = "X-Correlation-ID"
_VALID = re.compile(r"[A-Za-z0-9._:\-]{1,64}")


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
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER_NAME] = correlation_id
            await send(message)

        try:
            await self._app(scope, receive, send_with_header)
        finally:
            correlation_id_var.reset(token)
