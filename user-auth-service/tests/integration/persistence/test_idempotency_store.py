from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from src.application.idempotency import IdempotencyDecision, IdempotencyOutcome
from src.application.ports import UnitOfWork

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]
ACTOR = UUID("a0000000-0000-4000-8000-0000000000a1")
OTHER_ACTOR = UUID("a0000000-0000-4000-8000-0000000000a2")
KEY = UUID("c0000000-0000-4000-8000-0000000000c1")
T0 = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
NEW = IdempotencyOutcome.NEW


async def begin(
    new_uow: NewUow,
    *,
    actor: UUID = ACTOR,
    key: UUID = KEY,
    fingerprint: str = "fp-1",
    now: datetime = T0,
    ttl: int = 3600,
    stale: int = 120,
) -> IdempotencyDecision:
    async with new_uow() as uow:
        decision = await uow.idempotency.begin(
            actor_id=actor,
            key=key,
            method="POST",
            path="/p",
            fingerprint=fingerprint,
            now=now,
            ttl_seconds=ttl,
            in_progress_timeout_seconds=stale,
        )
        await uow.commit()
    return decision


async def complete(new_uow: NewUow, *, actor: UUID = ACTOR, key: UUID = KEY) -> None:
    async with new_uow() as uow:
        await uow.idempotency.complete(
            actor_id=actor, key=key, status=201, body={"user_id": "u-1", "setup_email_sent": True}
        )
        await uow.commit()


async def release(new_uow: NewUow, *, actor: UUID = ACTOR, key: UUID = KEY) -> None:
    async with new_uow() as uow:
        await uow.idempotency.release(actor_id=actor, key=key)
        await uow.commit()


async def test_first_use_is_new_and_a_second_use_is_in_progress(new_uow: NewUow) -> None:
    assert (await begin(new_uow)).outcome is NEW
    assert (await begin(new_uow)).outcome is IdempotencyOutcome.IN_PROGRESS


async def test_completed_requests_are_replayed_with_the_stored_result(new_uow: NewUow) -> None:
    await begin(new_uow)
    await complete(new_uow)

    decision = await begin(new_uow)

    assert decision.outcome is IdempotencyOutcome.REPLAY
    assert decision.response_status == 201
    assert decision.response_body == {"user_id": "u-1", "setup_email_sent": True}


async def test_same_key_with_another_request_is_reused(new_uow: NewUow) -> None:
    await begin(new_uow)
    assert (await begin(new_uow, fingerprint="fp-2")).outcome is IdempotencyOutcome.REUSED
    await complete(new_uow)
    assert (await begin(new_uow, fingerprint="fp-2")).outcome is IdempotencyOutcome.REUSED


async def test_release_frees_a_failed_request_for_a_retry(new_uow: NewUow) -> None:
    await begin(new_uow)
    await release(new_uow)
    assert (await begin(new_uow, fingerprint="fp-2")).outcome is NEW


async def test_release_never_deletes_a_completed_record(new_uow: NewUow) -> None:
    await begin(new_uow)
    await complete(new_uow)
    await release(new_uow)
    assert (await begin(new_uow)).outcome is IdempotencyOutcome.REPLAY


async def test_keys_are_scoped_to_the_actor(new_uow: NewUow) -> None:
    assert (await begin(new_uow, actor=ACTOR)).outcome is NEW
    assert (await begin(new_uow, actor=OTHER_ACTOR)).outcome is NEW


async def test_expired_records_start_over(new_uow: NewUow) -> None:
    await begin(new_uow, ttl=3600)
    await complete(new_uow)
    later = T0 + timedelta(seconds=3601)
    assert (await begin(new_uow, now=later, fingerprint="fp-2")).outcome is NEW
    assert (await begin(new_uow, now=later, fingerprint="fp-2")).outcome is (
        IdempotencyOutcome.IN_PROGRESS
    )


async def test_abandoned_in_progress_records_can_be_taken_over(new_uow: NewUow) -> None:
    await begin(new_uow, stale=120)
    almost = T0 + timedelta(seconds=119)
    assert (await begin(new_uow, now=almost, stale=120)).outcome is IdempotencyOutcome.IN_PROGRESS
    stale = T0 + timedelta(seconds=121)
    assert (await begin(new_uow, now=stale, stale=120)).outcome is NEW


async def test_concurrent_claims_have_exactly_one_winner(new_uow: NewUow) -> None:
    outcomes = await asyncio.gather(begin(new_uow), begin(new_uow))
    assert sorted(decision.outcome.value for decision in outcomes) == ["in_progress", "new"]


async def test_the_table_stores_no_personal_data(new_uow: NewUow, engine: AsyncEngine) -> None:
    await begin(new_uow)
    await complete(new_uow)
    async with engine.connect() as connection:
        body = await connection.scalar(sa.text("SELECT response_body::text FROM idempotency_keys"))
    assert body is not None
    assert "@" not in body
