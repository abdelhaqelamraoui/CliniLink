"""Read-only queries for other services (served under /internal/v1)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from src.application.ports import UnitOfWork
from src.domain.errors import UserNotFoundError
from src.domain.role import Role
from src.domain.value_objects import AccountStatus, AssignmentTarget, RoleName

UowFactory = Callable[[], UnitOfWork]


@dataclass(frozen=True, slots=True)
class AuthorizationContext:
    user_id: UUID
    status: AccountStatus
    roles: tuple[RoleName, ...]
    permissions: tuple[str, ...]
    version: int
    staff_assignments: tuple[AssignmentTarget, ...]
    staff_assignments_version: int


@dataclass(frozen=True, slots=True)
class Contact:
    user_id: UUID
    status: AccountStatus
    email: str | None  # None unless the account is ACTIVE
    first_name: str
    last_name: str


@dataclass(frozen=True, slots=True)
class SnapshotRow:
    staff_user_id: UUID
    status: AccountStatus
    version: int
    targets: tuple[AssignmentTarget, ...]


@dataclass(frozen=True, slots=True)
class SnapshotPage:
    rows: tuple[SnapshotRow, ...]
    total: int


async def get_authorization_context(
    uow_factory: UowFactory, policy: Mapping[RoleName, Role], user_id: UUID
) -> AuthorizationContext:
    """Deny by default: permissions and assignments are returned for ACTIVE accounts only."""
    async with uow_factory() as uow:
        account = await uow.users.get(user_id)
        if account is None:
            raise UserNotFoundError("no account exists with this id")

        active = account.status is AccountStatus.ACTIVE
        permissions: set[str] = set()
        targets: tuple[AssignmentTarget, ...] = ()
        assignments_version = 0
        if active:
            for role in account.roles:
                definition = policy.get(role)
                if definition is not None:
                    permissions |= {permission.code for permission in definition.permissions}
            if account.role is RoleName.STAFF:
                assignment = await uow.staff_assignments.get(user_id)
                targets = tuple(sorted(assignment.targets))
                assignments_version = assignment.version

    return AuthorizationContext(
        user_id=user_id,
        status=account.status,
        roles=tuple(sorted(account.roles)),
        permissions=tuple(sorted(permissions)),
        version=account.version,
        staff_assignments=targets,
        staff_assignments_version=assignments_version,
    )


async def get_contact(uow_factory: UowFactory, user_id: UUID) -> Contact:
    """Name and, for an ACTIVE account only, the email address."""
    async with uow_factory() as uow:
        account = await uow.users.get(user_id)
        if account is None:
            raise UserNotFoundError("no account exists with this id")
    return Contact(
        user_id=user_id,
        status=account.status,
        email=str(account.email) if account.status is AccountStatus.ACTIVE else None,
        first_name=account.full_name.first_name,
        last_name=account.full_name.last_name,
    )


async def staff_assignment_snapshot(
    uow_factory: UowFactory, *, page: int, limit: int
) -> SnapshotPage:
    """Every staff member that currently has at least one target, ordered by staff id."""
    async with uow_factory() as uow:
        everything = await uow.staff_assignments.list_all()
        window = everything[(page - 1) * limit : page * limit]
        rows: list[SnapshotRow] = []
        for assignment in window:
            account = await uow.users.get(assignment.staff_user_id)
            if account is None:
                continue
            rows.append(
                SnapshotRow(
                    staff_user_id=assignment.staff_user_id,
                    status=account.status,
                    version=assignment.version,
                    targets=tuple(sorted(assignment.targets)),
                )
            )
    return SnapshotPage(rows=tuple(rows), total=len(everything))
