"""Runs an operation at most once per (actor, Idempotency-Key)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from src.application.idempotency import IdempotencyOutcome, request_fingerprint
from src.application.ports import UnitOfWork
from src.domain.errors import IdempotencyKeyReusedError, RequestInProgressError

logger = logging.getLogger(__name__)

UowFactory = Callable[[], UnitOfWork]

IDEMPOTENCY_TTL_SECONDS = 24 * 3600
IN_PROGRESS_TIMEOUT_SECONDS = 120


@dataclass(frozen=True, slots=True)
class IdempotentResult:
    body: Mapping[str, Any]
    replayed: bool


async def _release_key(uow_factory: UowFactory, actor_id: UUID, key: UUID) -> None:
    try:
        async with uow_factory() as uow:
            await uow.idempotency.release(actor_id=actor_id, key=key)
            await uow.commit()
    except Exception:
        logger.error("could not release idempotency key %s; it expires on its own", key)


async def run_idempotent(
    uow_factory: UowFactory,
    *,
    actor_id: UUID,
    key: UUID,
    method: str,
    path: str,
    payload: Mapping[str, Any],
    now: datetime,
    status: int,
    execute: Callable[[], Awaitable[Mapping[str, Any]]],
) -> IdempotentResult:
    """Claim the key, run ``execute`` once, store its (personal-data-free) result.

    ``execute`` returns the small body to store (ids and flags only). A failure releases the key
    so the client can retry with the SAME key.
    """
    fingerprint = request_fingerprint(method, path, payload)

    async with uow_factory() as uow:
        decision = await uow.idempotency.begin(
            actor_id=actor_id,
            key=key,
            method=method,
            path=path,
            fingerprint=fingerprint,
            now=now,
            ttl_seconds=IDEMPOTENCY_TTL_SECONDS,
            in_progress_timeout_seconds=IN_PROGRESS_TIMEOUT_SECONDS,
        )
        await uow.commit()  # visible to concurrent duplicates before the work starts

    if decision.outcome is IdempotencyOutcome.REUSED:
        raise IdempotencyKeyReusedError(
            "this Idempotency-Key was already used for a different request"
        )
    if decision.outcome is IdempotencyOutcome.IN_PROGRESS:
        raise RequestInProgressError("this request is still being processed; retry shortly")
    if decision.outcome is IdempotencyOutcome.REPLAY:
        return IdempotentResult(decision.response_body or {}, replayed=True)

    try:
        body = await execute()
    except BaseException:
        await asyncio.shield(_release_key(uow_factory, actor_id, key))
        raise

    try:
        async with uow_factory() as uow:
            await uow.idempotency.complete(
                actor_id=actor_id, key=key, status=status, body=dict(body)
            )
            await uow.commit()
    except Exception:
        # The work is done; only the replay record is missing. Do not fail the request.
        logger.error("could not store the idempotent result for key %s", key)
    return IdempotentResult(body, replayed=False)
