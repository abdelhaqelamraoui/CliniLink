"""Administrative user use cases (list, read, create)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from src.application.identity import IdentityProvider
from src.application.identity_sagas import create_privileged_account
from src.application.idempotency_runner import run_idempotent
from src.application.ports import UnitOfWork
from src.domain.errors import UserNotFoundError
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

UowFactory = Callable[[], UnitOfWork]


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
    async def execute() -> Mapping[str, Any]:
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
        return {"user_id": str(result.user_id), "setup_email_sent": result.setup_email_sent}

    outcome = await run_idempotent(
        uow_factory,
        actor_id=actor.user_id,
        key=key,
        method="POST",
        path=path,
        payload=payload,
        now=now,
        status=201,
        execute=execute,
    )
    return CreatedAccount(
        user_id=UUID(str(outcome.body["user_id"])),
        setup_email_sent=bool(outcome.body.get("setup_email_sent")),
        replayed=outcome.replayed,
    )
