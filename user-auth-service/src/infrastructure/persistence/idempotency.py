"""Idempotency store on the ``idempotency_keys`` table."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.idempotency import IdempotencyDecision, IdempotencyOutcome
from src.infrastructure.persistence.models import IdempotencyKeyModel as Row

_IN_PROGRESS = "IN_PROGRESS"
_COMPLETED = "COMPLETED"
_MAX_ATTEMPTS = 3


class SqlAlchemyIdempotencyStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def begin(
        self,
        *,
        actor_id: UUID,
        key: UUID,
        method: str,
        path: str,
        fingerprint: str,
        now: datetime,
        ttl_seconds: int,
        in_progress_timeout_seconds: int,
    ) -> IdempotencyDecision:
        claim: dict[str, Any] = {
            "method": method,
            "path": path,
            "request_fingerprint": fingerprint,
            "state": _IN_PROGRESS,
            "response_status": None,
            "response_body": None,
            "created_at": now,
            "expires_at": now + timedelta(seconds=ttl_seconds),
        }
        stale_before = now - timedelta(seconds=in_progress_timeout_seconds)

        for _ in range(_MAX_ATTEMPTS):
            inserted = await self._session.execute(
                pg_insert(Row)
                .values(actor_id=actor_id, key=key, **claim)
                .on_conflict_do_nothing(index_elements=[Row.actor_id, Row.key])
                .returning(Row.key)
            )
            if inserted.first() is not None:
                return IdempotencyDecision(IdempotencyOutcome.NEW)

            row = (
                await self._session.execute(
                    select(Row)
                    .where(Row.actor_id == actor_id, Row.key == key)
                    .execution_options(populate_existing=True)
                )
            ).scalar_one_or_none()
            if row is None:
                continue  # deleted concurrently: try to insert again

            if row.expires_at <= now:
                if await self._take_over(actor_id, key, claim, Row.expires_at <= now):
                    return IdempotencyDecision(IdempotencyOutcome.NEW)
                continue
            if row.request_fingerprint != fingerprint:
                return IdempotencyDecision(IdempotencyOutcome.REUSED)
            if row.state == _COMPLETED:
                return IdempotencyDecision(
                    IdempotencyOutcome.REPLAY,
                    response_status=row.response_status,
                    response_body=row.response_body,
                )
            if row.created_at <= stale_before and await self._take_over(
                actor_id,
                key,
                claim,
                sa.and_(Row.state == _IN_PROGRESS, Row.created_at == row.created_at),
            ):
                return IdempotencyDecision(IdempotencyOutcome.NEW)
            return IdempotencyDecision(IdempotencyOutcome.IN_PROGRESS)
        return IdempotencyDecision(IdempotencyOutcome.IN_PROGRESS)

    async def complete(
        self, *, actor_id: UUID, key: UUID, status: int, body: Mapping[str, Any]
    ) -> None:
        await self._session.execute(
            update(Row)
            .where(Row.actor_id == actor_id, Row.key == key)
            .values(state=_COMPLETED, response_status=status, response_body=dict(body))
            .execution_options(synchronize_session=False)
        )

    async def release(self, *, actor_id: UUID, key: UUID) -> None:
        await self._session.execute(
            delete(Row).where(Row.actor_id == actor_id, Row.key == key, Row.state == _IN_PROGRESS)
        )

    async def _take_over(
        self,
        actor_id: UUID,
        key: UUID,
        claim: Mapping[str, Any],
        condition: sa.ColumnElement[bool],
    ) -> bool:
        result = await self._session.execute(
            update(Row)
            .where(Row.actor_id == actor_id, Row.key == key, condition)
            .values(**claim)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1
