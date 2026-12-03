"""Repairs drift of Keycloak against MS1 (MS1 is the single writer and the authority)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from src.application.identity import IdentityProvider
from src.application.ports import UnitOfWork
from src.domain.errors import IdentityProviderUnavailableError
from src.domain.user_account import UserAccount
from src.domain.value_objects import AccountStatus

UowFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    checked: int
    enabled_fixed: int
    roles_fixed: int
    missing_in_identity_provider: tuple[UUID, ...]
    aborted: bool


async def _reconcile_one(
    identity: IdentityProvider, account: UserAccount
) -> tuple[bool, bool, bool]:
    """Returns (missing, enabled_fixed, roles_fixed)."""
    remote = await identity.get_user(account.id)
    if remote is None:
        return True, False, False

    enabled_fixed = False
    wanted_enabled = account.status is AccountStatus.ACTIVE
    if remote.enabled != wanted_enabled:
        await identity.set_enabled(account.id, wanted_enabled)
        if not wanted_enabled:
            await identity.logout_all_sessions(account.id)
        enabled_fixed = True

    roles_fixed = False
    if await identity.get_roles(account.id) != account.roles:
        await identity.set_single_role(account.id, account.role)
        roles_fixed = True
    return False, enabled_fixed, roles_fixed


async def reconcile_identity(
    uow_factory: UowFactory, identity: IdentityProvider, *, page_size: int = 100
) -> ReconciliationReport:
    checked = enabled_fixed = roles_fixed = 0
    missing: list[UUID] = []
    page = 1
    while True:
        async with uow_factory() as uow:
            batch = await uow.users.search(
                text=None, role=None, status=None, page=page, limit=page_size
            )
        for account in batch.items:
            if account.status is AccountStatus.PENDING:
                continue
            checked += 1
            try:
                is_missing, fixed_enabled, fixed_roles = await _reconcile_one(identity, account)
            except IdentityProviderUnavailableError:
                return ReconciliationReport(
                    checked, enabled_fixed, roles_fixed, tuple(missing), aborted=True
                )
            if is_missing:
                missing.append(account.id)
            enabled_fixed += int(fixed_enabled)
            roles_fixed += int(fixed_roles)
        if page * page_size >= batch.total:
            break
        page += 1
    return ReconciliationReport(checked, enabled_fixed, roles_fixed, tuple(missing), aborted=False)
