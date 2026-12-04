"""Repository interfaces (ports). Implemented in infrastructure; no framework imports here."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from src.domain.role import Role
from src.domain.staff_assignment import StaffAssignment
from src.domain.user_account import UserAccount
from src.domain.value_objects import AccountStatus, Email, RoleName


@dataclass(frozen=True, slots=True)
class UserPage:
    items: tuple[UserAccount, ...]
    total: int


class UserAccountRepository(Protocol):
    async def get(self, user_id: UUID) -> UserAccount | None: ...

    async def get_by_email(self, email: Email) -> UserAccount | None: ...

    async def save(self, account: UserAccount) -> None:
        """Insert a new account (persisted_version == 0) or update with optimistic locking.

        Raises EmailAlreadyRegistered, ProfileAlreadyExists or VersionConflict.
        """
        ...

    async def search(
        self,
        *,
        text: str | None,
        role: RoleName | None,
        status: AccountStatus | None,
        page: int,
        limit: int,
    ) -> UserPage: ...

    async def lock_super_admin_guard(self) -> None:
        """Serialise changes that could remove the last active SUPER_ADMIN.

        The lock is held until the current transaction ends. Read fresh data AFTER taking it.
        """
        ...


class StaffAssignmentRepository(Protocol):
    async def get(self, staff_user_id: UUID) -> StaffAssignment:
        """Always returns an aggregate; an empty one (version 0) when nothing is stored."""
        ...

    async def save(self, assignment: StaffAssignment) -> None:
        """Raises VersionConflict on concurrent change, 
        UserNotFound if the staff user is unknown.
        """
        ...

    async def list_all(self) -> list[StaffAssignment]:
        """Every staff user that currently has at least one target (bootstrap snapshot)."""
        ...


class RoleRepository(Protocol):
    async def list_all(self) -> list[Role]: ...

    async def replace_all(self, roles: Sequence[Role]) -> None:
        """Make the stored roles, permissions and links equal to ``roles`` (idempotent)."""
        ...
