from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from src.application.identity import IdentityProvider
from src.application.identity_sagas import create_privileged_account
from src.application.idempotency import IdempotencyOutcome, request_fingerprint
from src.application.ports import UnitOfWork
from src.domain.errors import IdempotencyKeyReusedError, RequestInProgressError, UserNotFoundError
from src.domain.repositories import UserPage
from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    AccountStatus,
    Actor,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)

logger = logging.getLogger(__name__)

UowFactory = Callable[[], UnitOfWork]

IDEMPOTENCY_TTL_SECONDS = 24 * 3600
IN_PROGRESS_TIMEOUT_SECONDS = 120


@dataclass(frozen=True, slots=True)
class CreatedAccount:
    user_id: UUID
    setup_email_sent: bool
    replayed: bool


async def list_users(
    uow_factory: UowFactory,
    *,
    text: str | None,
    role: RoleName | None,
    status: AccountStatus | None,
    page: int,
    limit: int,
) -> UserPage:
    async with uow_factory() as uow:
        return await uow.users.search(text=text, role=role, status=status, page=page, limit=limit)


async def get_user(uow_factory: UowFactory, user_id: UUID) -> UserAccount:
    async with uow_factory() as uow:
        account = await uow.users.get(user_id)
    if account is None:
        raise UserNotFoundError("no account exists with this id")
    return account


async def _release_key(uow_factory: UowFactory, actor_id: UUID, key: UUID) -> None:
    try:
        async with uow_factory() as uow:
            await uow.idempotency.release(actor_id=actor_id, key=key)
            await uow.commit()
    except Exception:
        logger.error("could not release idempotency key %s; it expires on its own", key)


async def create_account_idempotent(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    key: UUID,
    path: str,
    payload: Mapping[str, Any],
    email: Email,
    full_name: FullName,
    role: RoleName,
    phone: PhoneNumber | None,
    date_of_birth: DateOfBirth | None,
    now: datetime,
    correlation_id: str | None,
) -> CreatedAccount:
    fingerprint = request_fingerprint("POST", path, payload)

    async with uow_factory() as uow:
        decision = await uow.idempotency.begin(
            actor_id=actor.user_id,
            key=key,
            method="POST",
            path=path,
            fingerprint=fingerprint,
            now=now,
            ttl_seconds=IDEMPOTENCY_TTL_SECONDS,
            in_progress_timeout_seconds=IN_PROGRESS_TIMEOUT_SECONDS,
        )
        await uow.commit()  # visible to concurrent duplicates before the saga starts

    if decision.outcome is IdempotencyOutcome.REUSED:
        raise IdempotencyKeyReusedError(
            "this Idempotency-Key was already used for a different request"
        )
    if decision.outcome is IdempotencyOutcome.IN_PROGRESS:
        raise RequestInProgressError("this request is still being processed; retry shortly")
    if decision.outcome is IdempotencyOutcome.REPLAY:
        stored = decision.response_body or {}
        return CreatedAccount(
            user_id=UUID(str(stored["user_id"])),
            setup_email_sent=bool(stored.get("setup_email_sent")),
            replayed=True,
        )

    try:
        result = await create_privileged_account(
            uow_factory,
            identity,
            actor=actor,
            email=email,
            full_name=full_name,
            role=role,
            phone=phone,
            date_of_birth=date_of_birth,
            now=now,
            correlation_id=correlation_id,
        )
    except BaseException:
        await asyncio.shield(_release_key(uow_factory, actor.user_id, key))
        raise

    try:
        async with uow_factory() as uow:
            await uow.idempotency.complete(
                actor_id=actor.user_id,
                key=key,
                status=201,
                body={"user_id": str(result.user_id), "setup_email_sent": result.setup_email_sent},
            )
            await uow.commit()
    except Exception:
        # The account exists; only the replay record is missing. Do not fail the request.
        logger.error("could not store the idempotent result for key %s", key)
    return CreatedAccount(result.user_id, result.setup_email_sent, replayed=False)
