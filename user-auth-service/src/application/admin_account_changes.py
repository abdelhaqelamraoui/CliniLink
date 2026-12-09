"""Administrative changes that must stay in sync with Keycloak: role, deactivate, reactivate.
(The own-profile name change in profile.py follows the same pattern.)

Pattern: stage the MS1 change in the unit of work (flushed, NOT committed) -> call Keycloak ->
commit. If Keycloak fails nothing is committed; if Keycloak had already changed, it is restored
(best effort, reconciliation repairs the rest). A repeated command re-applies the Keycloak side,
so it also repairs drift.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from src.application.idempotency_runner import run_idempotent
from src.application.identity import IdentityProvider
from src.application.ports import AuditEntry, UnitOfWork
from src.domain.errors import (
    IdentityProviderUnavailableError,
    LastSuperAdminError,
    UserNotFoundError,
    VersionConflictError,
)
from src.domain.user_account import UserAccount
from src.domain.value_objects import AccountStatus, Actor, RoleName

logger = logging.getLogger(__name__)

UowFactory = Callable[[], UnitOfWork]
Action = Callable[[], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class ChangeResult:
    account: UserAccount
    replayed: bool = False


# ---------------------------------------------------------------------------- helpers


async def _load_target(uow: UnitOfWork, target_id: UUID) -> UserAccount:
    """Load the target. For an active SUPER_ADMIN take the guard lock, then read it again."""
    account = await uow.users.get(target_id)
    if account is None:
        raise UserNotFoundError("no account exists with this id")
    if account.role is RoleName.SUPER_ADMIN and account.status is AccountStatus.ACTIVE:
        await uow.users.lock_super_admin_guard()
        account = await uow.users.get(target_id)  # fresh copy under the lock
        if account is None:
            raise UserNotFoundError("no account exists with this id")
    return account


async def _require_another_active_super_admin(uow: UnitOfWork) -> None:
    active = await uow.users.search(
        text=None, role=RoleName.SUPER_ADMIN, status=AccountStatus.ACTIVE, page=1, limit=1
    )
    if active.total <= 1:
        raise LastSuperAdminError("the last active SUPER_ADMIN cannot be demoted or deactivated")


async def _best_effort(action: Action, what: str) -> None:
    try:
        await action()
    except Exception:
        logger.error("compensation failed (%s): the identity provider needs reconciliation", what)


async def sync_and_commit(
    uow: UnitOfWork, *, sync: Action, restore: Action | None, restore_label: str
) -> None:
    """Apply the Keycloak change, then commit. ``restore`` runs if either of them fails."""
    try:
        try:
            await sync()
        except UserNotFoundError as error:
            raise IdentityProviderUnavailableError(
                "the account has no identity in the identity provider; run reconciliation"
            ) from error
        await uow.commit()
    except BaseException:
        if restore is not None:
            await asyncio.shield(_best_effort(restore, restore_label))
        raise


async def _read(uow_factory: UowFactory, user_id: UUID) -> UserAccount:
    async with uow_factory() as uow:
        account = await uow.users.get(user_id)
    if account is None:
        raise UserNotFoundError("no account exists with this id")
    return account


# ------------------------------------------------------------------------------ role


async def change_account_role(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    target_id: UUID,
    new_role: RoleName,
    expected_version: int | None,
    now: datetime,
    correlation_id: str | None,
) -> UserAccount:
    """Replace the single role of an account (MS1 and Keycloak)."""
    async with uow_factory() as uow:
        account = await _load_target(uow, target_id)
        if expected_version is not None and expected_version != account.version:
            raise VersionConflictError("the account was modified; reload it and retry")

        previous_role = account.role
        was_active_super_admin = (
            previous_role is RoleName.SUPER_ADMIN and account.status is AccountStatus.ACTIVE
        )
        changed = account.change_role(new_role=new_role, actor=actor, now=now)

        if changed:
            if was_active_super_admin:
                await _require_another_active_super_admin(uow)
            await uow.users.save(account)
            events = account.pull_events()

            cleared = 0
            if previous_role is RoleName.STAFF:  # no longer staff: drop its assignments
                assignment = await uow.staff_assignments.get(account.id)
                before = len(assignment.targets)
                if assignment.replace_targets([], actor=actor, staff=account, now=now):
                    await uow.staff_assignments.save(assignment)
                    events += assignment.pull_events()
                    cleared = before

            await uow.outbox.add(events, correlation_id=correlation_id)
            await uow.audit.append(
                AuditEntry(
                    occurred_at=now,
                    actor_id=actor.user_id,
                    action="user.role_changed",
                    target_type="user",
                    target_id=account.id,
                    correlation_id=correlation_id,
                    details={
                        "previous_role": previous_role.value,
                        "new_role": new_role.value,
                        "staff_targets_cleared": cleared,
                    },
                )
            )

        await sync_and_commit(
            uow,
            sync=lambda: identity.set_single_role(account.id, new_role),
            restore=(lambda: identity.set_single_role(account.id, previous_role))
            if changed
            else None,
            restore_label="role",
        )
        return account


# ------------------------------------------------------------------------ deactivate


async def apply_deactivation(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    target_id: UUID,
    now: datetime,
    correlation_id: str | None,
) -> UserAccount:
    async with uow_factory() as uow:
        account = await _load_target(uow, target_id)
        was_active_super_admin = (
            account.role is RoleName.SUPER_ADMIN and account.status is AccountStatus.ACTIVE
        )
        changed = account.deactivate(actor=actor, now=now)

        if changed:
            if was_active_super_admin:
                await _require_another_active_super_admin(uow)
            await uow.users.save(account)
            await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
            await uow.audit.append(
                AuditEntry(
                    occurred_at=now,
                    actor_id=actor.user_id,
                    action="user.deactivated",
                    target_type="user",
                    target_id=account.id,
                    correlation_id=correlation_id,
                    details={"role": account.role.value},
                )
            )

        async def sync() -> None:
            await identity.set_enabled(account.id, False)
            await identity.logout_all_sessions(account.id)

        await sync_and_commit(
            uow,
            sync=sync,
            restore=(lambda: identity.set_enabled(account.id, True)) if changed else None,
            restore_label="re-enable after failed deactivation",
        )
        return account


async def apply_reactivation(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    target_id: UUID,
    now: datetime,
    correlation_id: str | None,
) -> UserAccount:
    async with uow_factory() as uow:
        account = await _load_target(uow, target_id)
        changed = account.reactivate(actor=actor, now=now)

        if changed:
            await uow.users.save(account)
            await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
            await uow.audit.append(
                AuditEntry(
                    occurred_at=now,
                    actor_id=actor.user_id,
                    action="user.reactivated",
                    target_type="user",
                    target_id=account.id,
                    correlation_id=correlation_id,
                    details={"role": account.role.value},
                )
            )

        await sync_and_commit(
            uow,
            sync=lambda: identity.set_enabled(account.id, True),
            restore=(lambda: identity.set_enabled(account.id, False)) if changed else None,
            restore_label="disable after failed reactivation",
        )
        return account


# ------------------------------------------------------- idempotent POST entry points


async def deactivate_account(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    target_id: UUID,
    key: UUID,
    path: str,
    now: datetime,
    correlation_id: str | None,
) -> ChangeResult:
    async def execute() -> Mapping[str, Any]:
        await apply_deactivation(
            uow_factory,
            identity,
            actor=actor,
            target_id=target_id,
            now=now,
            correlation_id=correlation_id,
        )
        return {"user_id": str(target_id)}

    outcome = await run_idempotent(
        uow_factory,
        actor_id=actor.user_id,
        key=key,
        method="POST",
        path=path,
        payload={},
        now=now,
        status=200,
        execute=execute,
    )
    return ChangeResult(await _read(uow_factory, target_id), outcome.replayed)


async def reactivate_account(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    *,
    actor: Actor,
    target_id: UUID,
    key: UUID,
    path: str,
    now: datetime,
    correlation_id: str | None,
) -> ChangeResult:
    async def execute() -> Mapping[str, Any]:
        await apply_reactivation(
            uow_factory,
            identity,
            actor=actor,
            target_id=target_id,
            now=now,
            correlation_id=correlation_id,
        )
        return {"user_id": str(target_id)}

    outcome = await run_idempotent(
        uow_factory,
        actor_id=actor.user_id,
        key=key,
        method="POST",
        path=path,
        payload={},
        now=now,
        status=200,
        execute=execute,
    )
    return ChangeResult(await _read(uow_factory, target_id), outcome.replayed)
