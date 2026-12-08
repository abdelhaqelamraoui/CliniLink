"""Basic request validation: body size limit, JSON content type and well-formed JSON.

Field-level validation (required fields, formats, business rules) belongs to the services.
"""

from __future__ import annotations

import json

from starlette.requests import Request

from app.problems import GatewayError


def is_json_media_type(content_type: str | None) -> bool:
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    return media_type == "application/json" or (
        media_type.startswith("application/") and media_type.endswith("+json")
    )


def _too_large(max_bytes: int) -> GatewayError:
    return GatewayError(
        413, "PAYLOAD_TOO_LARGE", f"The request body must not exceed {max_bytes} bytes."
    )


async def read_json_body(request: Request, max_bytes: int) -> bytes:
    """The request body (possibly empty), or a 400 / 413 / 415 Problem Details error."""
    declared = request.headers.get("content-length")
    if declared is not None:
        if not declared.isdigit():
            raise GatewayError(400, "VALIDATION_FAILED", "Invalid Content-Length header.")
        if int(declared) > max_bytes:
            raise _too_large(max_bytes)

    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_bytes:
            raise _too_large(max_bytes)
        chunks.append(chunk)
    body = b"".join(chunks)
    if not body:
        return body

    if not is_json_media_type(request.headers.get("content-type")):
        raise GatewayError(
            415, "UNSUPPORTED_MEDIA_TYPE", "The request body must be sent as application/json."
        )
    try:
        json.loads(body)
    except (UnicodeDecodeError, ValueError):
        raise GatewayError(
            400, "VALIDATION_FAILED", "The request body is not valid JSON."
        ) from None
    return body
