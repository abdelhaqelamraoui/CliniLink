"""WebSocket proxy (/api/v1/ws/...), used for the live queues of MS4.

The handshake goes through the same route / authentication / rate-limit steps as HTTP. Browsers
cannot set headers on a WebSocket, so the token may also come as the ``access_token`` query
parameter; it is then sent upstream as an Authorization header, never in the URL. A refused
handshake gets a Problem Details HTTP response when the server supports it, otherwise a close.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect, WebSocketState
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from app.config import Settings
from app.correlation import HEADER_NAME, correlation_id_of
from app.gateway import admit, log_request
from app.problems import GatewayError, problem_from_error
from app.proxy import identity_headers
from app.routing import API_PREFIX, Service, service_base_url

logger = logging.getLogger(__name__)

router = APIRouter()

TOKEN_QUERY_PARAMETER = "access_token"
_CLOSE_POLICY_VIOLATION = 1008
_CLOSE_INTERNAL_ERROR = 1011
_CLOSE_TRY_AGAIN_LATER = 1013


def upstream_websocket_url(
    settings: Settings, service: Service, path: str, query: list[tuple[str, str]]
) -> str:
    base = httpx.URL(service_base_url(settings, service))
    scheme = "wss" if base.scheme == "https" else "ws"
    kept = [(name, value) for name, value in query if name != TOKEN_QUERY_PARAMETER]
    url = base.copy_with(
        scheme=scheme, path=base.path.rstrip("/") + path, query=urlencode(kept).encode() or None
    )
    return str(url)


async def _deny(websocket: WebSocket, error: GatewayError) -> None:
    try:
        await websocket.send_denial_response(problem_from_error(websocket, error))
    except RuntimeError:  # the server does not support denial responses
        code = _CLOSE_POLICY_VIOLATION if error.status < 500 else _CLOSE_TRY_AGAIN_LATER
        await websocket.close(code=code, reason=error.code)


async def _relay(websocket: WebSocket, upstream: ClientConnection) -> None:
    async def client_to_upstream() -> None:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("text") is not None:
                await upstream.send(message["text"])
            elif message.get("bytes") is not None:
                await upstream.send(message["bytes"])

    async def upstream_to_client() -> None:
        async for data in upstream:
            if isinstance(data, str):
                await websocket.send_text(data)
            else:
                await websocket.send_bytes(data)

    tasks = {
        asyncio.create_task(client_to_upstream()),
        asyncio.create_task(upstream_to_client()),
    }
    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
    for task in done:
        error = task.exception()
        if error is not None and not isinstance(error, ConnectionClosed | WebSocketDisconnect):
            logger.warning("websocket relay stopped: %s", type(error).__name__)


@router.websocket(f"{API_PREFIX}/ws/{{path:path}}")
async def websocket_proxy(websocket: WebSocket, path: str) -> None:
    settings: Settings = websocket.app.state.settings
    public_path = f"/ws/{path}"
    started = time.perf_counter()
    service: Service | None = None

    authorization = websocket.headers.get("authorization")
    query_token = websocket.query_params.get(TOKEN_QUERY_PARAMETER)
    if authorization is None and query_token:
        authorization = f"Bearer {query_token}"

    try:
        admission = await admit(websocket, public_path, "GET", authorization, websocket=True)
        service = admission.service
        headers = {HEADER_NAME: correlation_id_of(websocket)}
        if authorization and not admission.drop_authorization:
            headers["Authorization"] = authorization
        headers.update(identity_headers(admission.claims))
        url = upstream_websocket_url(
            settings, service, public_path, websocket.query_params.multi_items()
        )
        try:
            upstream = await connect(
                url, additional_headers=headers, open_timeout=settings.upstream_timeout_seconds
            )
        except TimeoutError:
            raise GatewayError(
                504, "GATEWAY_TIMEOUT", f"{service} did not answer in time. Try again later."
            ) from None
        except InvalidHandshake:
            raise GatewayError(
                502, "BAD_GATEWAY", f"{service} refused the WebSocket connection."
            ) from None
        except OSError:
            raise GatewayError(
                503, "SERVICE_UNAVAILABLE", f"{service} is unavailable. Try again later."
            ) from None
    except GatewayError as error:
        log_request(websocket, "WS", service, error.status, started)
        await _deny(websocket, error)
        return

    log_request(websocket, "WS", service, 101, started)
    try:
        await websocket.accept()
        await _relay(websocket, upstream)
    finally:
        await upstream.close()
        if websocket.application_state == WebSocketState.CONNECTED:
            code = upstream.close_code
            # 1005/1006 are reserved and cannot be sent: report a normal or an abnormal end.
            if code is None or code == 1005:
                code = 1000
            elif code == 1006:
                code = _CLOSE_INTERNAL_ERROR
            with contextlib.suppress(RuntimeError):
                await websocket.close(code=code)
