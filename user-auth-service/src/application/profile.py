from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from src.application.admin_account_changes import sync_and_commit
from src.application.auth import Principal
from src.application.identity import IdentityProvider
from src.application.ports import UnitOfWork
from src.domain.errors import (
    AccountDeactivatedError,
    ForbiddenOperationError,
    InvalidValueError,
    ProfileAlreadyExistsError,
    UserNotFoundError,
    VersionConflictError,
)
from src.domain.user_account import UserAccount
from src.domain.value_objects import (
    AccountStatus,
    DateOfBirth,
    Email,
    FullName,
    PhoneNumber,
    RoleName,
)

UowFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class ProvisionResult:
    account: UserAccount
    created: bool


def _require_active(account: UserAccount) -> None:
    if account.status is AccountStatus.DEACTIVATED:
        raise AccountDeactivatedError("the account is deactivated")
    if account.status is not AccountStatus.ACTIVE:
        raise ForbiddenOperationError("the account is not active")


def _optional_phone(raw: str | None) -> PhoneNumber | None:
    return PhoneNumber(raw) if raw is not None else None


def _optional_birth_date(raw: date | None, now: datetime) -> DateOfBirth | None:
    return DateOfBirth.of(raw, today=now.date()) if raw is not None else None


async def provision_own_profile(
    uow_factory: UowFactory,
    principal: Principal,
    *,
    now: datetime,
    correlation_id: str | None,
    phone: str | None = None,
    date_of_birth: date | None = None,
) -> ProvisionResult:
    """Idempotent just-in-time provisioning from token claims (PATIENT only)."""
    async with uow_factory() as uow:
        existing = await uow.users.get(principal.user_id)
    if existing is not None:
        _require_active(existing)
        return ProvisionResult(existing, created=False)

    if principal.roles != frozenset({RoleName.PATIENT}):
        raise ForbiddenOperationError("only a self-registered patient can create its own profile")
    if not principal.email_verified:
        raise ForbiddenOperationError("the email address is not verified")
    if not (principal.email and principal.first_name and principal.last_name):
        raise InvalidValueError(
            "token", "the email, given_name and family_name claims are required"
        )

    account = UserAccount.provision_self(
        user_id=principal.user_id,
        email=Email(principal.email),
        full_name=FullName(principal.first_name, principal.last_name),
        phone=_optional_phone(phone),
        date_of_birth=_optional_birth_date(date_of_birth, now),
        now=now,
    )
    try:
        async with uow_factory() as uow:
            await uow.users.save(account)
            await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
            await uow.commit()
    except ProfileAlreadyExistsError:
        # A concurrent first call won the race: behave like the idempotent repeat.
        async with uow_factory() as uow:
            winner = await uow.users.get(principal.user_id)
        if winner is None:
            raise
        _require_active(winner)
        return ProvisionResult(winner, created=False)
    return ProvisionResult(account, created=True)


async def get_own_profile(uow_factory: UowFactory, principal: Principal) -> UserAccount:
    async with uow_factory() as uow:
        account = await uow.users.get(principal.user_id)
    if account is None:
        raise UserNotFoundError("no profile exists yet; call POST /api/v1/users/me first")
    _require_active(account)
    return account


async def update_own_profile(
    uow_factory: UowFactory,
    identity: IdentityProvider,
    principal: Principal,
    *,
    first_name: str,
    last_name: str,
    phone: str | None,
    date_of_birth: date | None,
    expected_version: int | None,
    now: datetime,
    correlation_id: str | None,
) -> UserAccount:
    """Replace the editable fields. The email is never editable.

    The name is also Keycloak's (admin console, the tokens' given_name/family_name): it is set
    there before the commit, and put back if the commit fails. Saving an unchanged profile sets
    it again, which repairs a Keycloak name that drifted.
    """
    full_name = FullName(first_name, last_name)
    phone_value = _optional_phone(phone)
    birth_value = _optional_birth_date(date_of_birth, now)

    async with uow_factory() as uow:
        account = await uow.users.get(principal.user_id)
        if account is None:
            raise UserNotFoundError("no profile exists yet; call POST /api/v1/users/me first")
        _require_active(account)
        if expected_version is not None and expected_version != account.version:
            raise VersionConflictError("the profile was modified; reload it and retry")
        previous_name = account.full_name
        changed = account.update_profile(
            full_name=full_name, phone=phone_value, date_of_birth=birth_value, now=now
        )
        if changed:
            await uow.users.save(account)
            await uow.outbox.add(account.pull_events(), correlation_id=correlation_id)
        renamed = previous_name != full_name
        await sync_and_commit(
            uow,
            sync=lambda: identity.set_name(account.id, full_name),
            restore=(lambda: identity.set_name(account.id, previous_name)) if renamed else None,
            restore_label="name",
        )
        return account
