from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return request validation errors using the SAD Problem Details format."""

    content = {
        "type": "https://clinilink.com/errors/validation-failed",
        "title": "Validation Failed",
        "status": 400,
        "code": "VALIDATION_FAILED",
        "detail": "One or more fields are invalid.",
        "instance": request.url.path,
    }

    return JSONResponse(
        status_code=400,
        content=content,
        media_type="application/problem+json",
    )


def register_error_handlers(app: FastAPI) -> None:
    """Register standardized API exception handlers."""
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
