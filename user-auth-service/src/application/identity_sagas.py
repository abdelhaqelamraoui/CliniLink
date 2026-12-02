"""Sagas that touch both MS1 and Keycloak. Orchestration lives only here (decision 7)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.application.identity import IdentityProvider
from src.application.ports import AuditEntry, UnitOfWork
from src.domain.errors import (
    EmailAlreadyRegisteredError,
    IdentityProviderUnavailableError,
    RoleNotAssignableError,
)
from src.domain.policies import can_assign_role
from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    Actor,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)

logger = logging.getLogger(__name__)

UowFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class CreatePrivilegedAccountResult:
    user_id: UUID
    setup_email_sent: bool


async def _compensate(identity: IdentityProvider, user_id: UUID) -> None:
    try:
        await identity.delete_user(user_id)
    except Exception:
        logger.error(
            "compensation failed: identity %s was left behind and needs reconciliation", user_id
        )


async def create_privileged_account(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    email: Email,
    full_name: FullName,
    role: RoleName,
    now: datetime,
    correlation_id: str | None,
    phone: PhoneNumber | None = None,
    date_of_birth: DateOfBirth | None = None,
) -> CreatePrivilegedAccountResult:
    """Admin-created account: Keycloak user + exactly one role + MS1 account + event + audit.

    Saga: create (disabled) -> set single role -> enable -> commit MS1.
    Any failure after the Keycloak user exists deletes it (compensation).
    """
    if not can_assign_role(actor.role, role):
        raise RoleNotAssignableError("the actor may not create an account with this role")

    async with uow_factory() as uow:
        if await uow.users.get_by_email(email) is not None:
            raise EmailAlreadyRegisteredError("an account with this email already exists")

    user_id = await identity.create_user(email=email, full_name=full_name)
    try:
        await identity.set_single_role(user_id, role)
        await identity.set_enabled(user_id, True)
        async with uow_factory() as uow:
            account = UserAccount.create_by_admin(
                actor=actor,
                user_id=user_id,
                email=email,
                full_name=full_name,
                role=role,
                phone=phone,
                date_of_birth=date_of_birth,
                now=now,
            )
            await uow.users.save(account)
            await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
            await uow.audit.append(
                AuditEntry(
                    occurred_at=now,
                    actor_id=actor.user_id,
                    action="user.created",
                    target_type="user",
                    target_id=user_id,
                    correlation_id=correlation_id,
                    details={"role": role.value},
                )
            )
            await uow.commit()
    except BaseException:
        await asyncio.shield(_compensate(identity, user_id))
        raise

    try:
        await identity.send_account_setup_email(user_id)
        email_sent = True
    except IdentityProviderUnavailableError:
        logger.warning("account %s created but the setup e-mail could not be sent", user_id)
        email_sent = False
    return CreatePrivilegedAccountResult(user_id=user_id, setup_email_sent=email_sent)
