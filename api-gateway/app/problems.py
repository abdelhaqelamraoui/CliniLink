"""RFC 7807 Problem Details responses with the CliniLink error code and correlation id."""

from __future__ import annotations

import logging
from typing import Any, cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import HTTPConnection, Request

from app.correlation import HEADER_NAME, correlation_id_of

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"

TITLE_BY_CODE: dict[str, str] = {
    "VALIDATION_FAILED": "Validation Failed",
    "UNAUTHENTICATED": "Unauthenticated",
    "NOT_FOUND": "Not Found",
    "METHOD_NOT_ALLOWED": "Method Not Allowed",
    "PAYLOAD_TOO_LARGE": "Payload Too Large",
    "UNSUPPORTED_MEDIA_TYPE": "Unsupported Media Type",
    "RATE_LIMITED": "Too Many Requests",
    "INTERNAL_ERROR": "Internal Error",
    "BAD_GATEWAY": "Bad Gateway",
    "SERVICE_UNAVAILABLE": "Service Unavailable",
    "GATEWAY_TIMEOUT": "Gateway Timeout",
    "IDENTITY_PROVIDER_UNAVAILABLE": "Identity Provider Unavailable",
}


class GatewayError(Exception):
    """An error the gateway answers itself, rendered as a Problem Details response."""

    def __init__(
        self, status: int, code: str, detail: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.headers = headers


def problem_body(
    connection: HTTPConnection, *, status: int, code: str, detail: str
) -> dict[str, Any]:
    return {
        "type": f"https://clinilink.com/errors/{code.lower().replace('_', '-')}",
        "title": TITLE_BY_CODE.get(code, code.replace("_", " ").title()),
        "status": status,
        "code": code,
        "detail": detail,
        "instance": connection.url.path,
        "correlation_id": correlation_id_of(connection),
    }


def problem(
    connection: HTTPConnection,
    *,
    status: int,
    code: str,
    detail: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = problem_body(connection, status=status, code=code, detail=detail)
    response_headers = {HEADER_NAME: body["correlation_id"], **(headers or {})}
    return JSONResponse(
        body, status_code=status, media_type=PROBLEM_MEDIA_TYPE, headers=response_headers
    )


def problem_from_error(connection: HTTPConnection, error: GatewayError) -> JSONResponse:
    return problem(
        connection,
        status=error.status,
        code=error.code,
        detail=error.detail,
        headers=error.headers,
    )


async def _gateway_error(request: Request, exc: Exception) -> JSONResponse:
    return problem_from_error(request, cast(GatewayError, exc))


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    return problem(
        request, status=400, code="VALIDATION_FAILED", detail="One or more fields are invalid."
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(StarletteHTTPException, exc)
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(error.status_code, "HTTP_ERROR")
    detail = "No route matches this path." if error.status_code == 404 else str(error.detail)
    return problem(
        request,
        status=error.status_code,
        code=code,
        detail=detail,
        headers=dict(error.headers) if error.headers else None,
    )


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error")
    return problem(
        request, status=500, code="INTERNAL_ERROR", detail="An unexpected error occurred."
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(GatewayError, _gateway_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
