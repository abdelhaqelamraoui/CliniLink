import hashlib
import json
from typing import Any
from uuid import UUID

from fastapi import Response
from fastapi.responses import JSONResponse

from app.application.exceptions.idempotency_exceptions import (
    IdempotencyKeyReusedError,
)
from app.application.interfaces.unit_of_work import UnitOfWork


def calculate_request_hash(
    operation: str,
    payload: dict[str, Any],
) -> str:
    """Calculate a stable SHA-256 fingerprint for an API operation."""

    canonical_payload = json.dumps(
        {
            "operation": operation,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()


def replay_or_register(
    unit_of_work: UnitOfWork,
    operation: str,
    idempotency_key: UUID,
    payload: dict[str, Any],
) -> Response | None:
    """Replay a completed request or register a new idempotency key."""

    request_hash = calculate_request_hash(operation, payload)

    existing = unit_of_work.idempotency_repository.get(
        operation,
        idempotency_key,
    )

    if existing is not None:
        if existing["request_hash"] != request_hash:
            raise IdempotencyKeyReusedError

        if (
            existing["response_body"] is None
            or existing["response_status"] is None
        ):
            return JSONResponse(
                status_code=409,
                content={
                    "detail": "An operation with this idempotency key is still processing."
                },
            )

        return JSONResponse(
            status_code=existing["response_status"],
            content=existing["response_body"],
        )

    unit_of_work.idempotency_repository.register(
        operation,
        idempotency_key,
        request_hash,
    )

    return None


def save_idempotent_response(
    unit_of_work: UnitOfWork,
    operation: str,
    idempotency_key: UUID,
    response_body: dict[str, Any],
    response_status: int,
) -> None:
    """Save the response before committing the shared transaction."""

    unit_of_work.idempotency_repository.save_response(
        operation,
        idempotency_key,
        response_body,
        response_status,
    )
