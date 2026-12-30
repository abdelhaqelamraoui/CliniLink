"""Errors answered as Problem Details (RFC 9457) with a ``code``, like the other services."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.application.exceptions.report_exceptions import ApplicationError
from app.domain.exceptions.report_exceptions import ReportDomainError


class UnauthenticatedError(ApplicationError):
    status_code = 401
    code = "UNAUTHENTICATED"


def problem(status: int, code: str, detail: str, **extra: object) -> JSONResponse:
    return JSONResponse(
        {
            "type": "about:blank",
            "title": code.replace("_", " ").capitalize(),
            "status": status,
            "code": code,
            "detail": detail,
            **extra,
        },
        status_code=status,
        media_type="application/problem+json",
    )


def register(app: FastAPI) -> None:
    @app.exception_handler(ApplicationError)
    async def application_error(_: Request, e: ApplicationError) -> JSONResponse:
        return problem(e.status_code, e.code, str(e), **e.extra)

    @app.exception_handler(ReportDomainError)
    async def domain_error(_: Request, e: ReportDomainError) -> JSONResponse:
        return problem(e.status_code, e.code, str(e))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, e: RequestValidationError) -> JSONResponse:
        details = [{"loc": list(err["loc"]), "msg": err["msg"]} for err in e.errors()]
        return problem(422, "VALIDATION_FAILED", "The request is invalid.", errors=details)
