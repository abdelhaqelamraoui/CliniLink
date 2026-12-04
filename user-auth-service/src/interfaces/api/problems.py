"""RFC 7807 error responses and the mapping from domain errors to HTTP."""

from __future__ import annotations

import logging
from typing import Any, cast
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.domain.errors import DomainError, UnauthenticatedError

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"
UNAUTHENTICATED_DETAIL = "The access token is missing, invalid or expired."

STATUS_BY_CODE: dict[str, int] = {
    "VALIDATION_FAILED": 400,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "ROLE_NOT_ASSIGNABLE": 403,
    "ACCOUNT_DEACTIVATED": 403,
    "USER_NOT_FOUND": 404,
    "EMAIL_ALREADY_REGISTERED": 409,
    "PROFILE_ALREADY_EXISTS": 409,
    "VERSION_CONFLICT": 409,
    "REQUEST_IN_PROGRESS": 409,
    "LAST_SUPER_ADMIN": 409,
    "IDEMPOTENCY_KEY_REUSED": 422,
    "RATE_LIMITED": 429,
    "IDENTITY_PROVIDER_UNAVAILABLE": 503,
}
TITLE_BY_CODE: dict[str, str] = {
    "VALIDATION_FAILED": "Validation Failed",
    "UNAUTHENTICATED": "Unauthenticated",
    "FORBIDDEN": "Forbidden",
    "ROLE_NOT_ASSIGNABLE": "Role Not Assignable",
    "ACCOUNT_DEACTIVATED": "Account Deactivated",
    "USER_NOT_FOUND": "User Not Found",
    "EMAIL_ALREADY_REGISTERED": "Email Already Registered",
    "PROFILE_ALREADY_EXISTS": "Profile Already Exists",
    "VERSION_CONFLICT": "Version Conflict",
    "REQUEST_IN_PROGRESS": "Request In Progress",
    "LAST_SUPER_ADMIN": "Last Super Administrator",
    "IDEMPOTENCY_KEY_REUSED": "Idempotency Key Reused",
    "IDENTITY_PROVIDER_UNAVAILABLE": "Identity Provider Unavailable",
    "NOT_FOUND": "Not Found",
    "METHOD_NOT_ALLOWED": "Method Not Allowed",
    "INTERNAL_ERROR": "Internal Error",
}


def correlation_id_of(request: Request) -> str:
    return str(getattr(request.state, "correlation_id", None) or uuid4())


def problem(
    request: Request,
    *,
    status: int,
    code: str,
    detail: str,
    errors: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    correlation_id = correlation_id_of(request)
    body: dict[str, Any] = {
        "type": f"https://clinilink.com/errors/{code.lower().replace('_', '-')}",
        "title": TITLE_BY_CODE.get(code, code.replace("_", " ").title()),
        "status": status,
        "code": code,
        "detail": detail,
        "instance": request.url.path,
        "correlation_id": correlation_id,
    }
    if errors:
        body["errors"] = errors
    response_headers = {"X-Correlation-ID": correlation_id, **(headers or {})}
    return JSONResponse(
        body, status_code=status, media_type=PROBLEM_MEDIA_TYPE, headers=response_headers
    )


async def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(DomainError, exc)
    status = STATUS_BY_CODE.get(error.code, 400)
    if isinstance(error, UnauthenticatedError):
        return problem(
            request,
            status=401,
            code=error.code,
            detail=UNAUTHENTICATED_DETAIL,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return problem(request, status=status, code=error.code, detail=error.message)


async def _validation_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(RequestValidationError, exc)
    details = [
        {"field": ".".join(str(part) for part in item["loc"]), "message": str(item["msg"])}
        for item in error.errors()
    ]
    return problem(
        request,
        status=400,
        code="VALIDATION_FAILED",
        detail="One or more fields are invalid.",
        errors=details,
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(StarletteHTTPException, exc)
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(error.status_code, "HTTP_ERROR")
    return problem(
        request,
        status=error.status_code,
        code=code,
        detail=str(error.detail),
        headers=dict(error.headers) if error.headers else None,
    )


async def _unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled error (correlation_id=%s)", correlation_id_of(request))
    return problem(
        request,
        status=500,
        code="INTERNAL_ERROR",
        detail="An unexpected error occurred.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
