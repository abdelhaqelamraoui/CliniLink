"""Unit-of-work wrapper that fails at commit (a database outage AFTER Keycloak was changed)."""

from __future__ import annotations

from types import TracebackType
from typing import Self

from src.application.ports import AuditLog, IdempotencyStore, OutboxWriter, UnitOfWork
from src.domain.repositories import (
    RoleRepository,
    StaffAssignmentRepository,
    UserAccountRepository,
)


class CommitFails:
    def __init__(self, inner: UnitOfWork) -> None:
        self._inner = inner

    @property
    def users(self) -> UserAccountRepository:
        return self._inner.users

    @property
    def staff_assignments(self) -> StaffAssignmentRepository:
        return self._inner.staff_assignments

    @property
    def roles(self) -> RoleRepository:
        return self._inner.roles

    @property
    def outbox(self) -> OutboxWriter:
        return self._inner.outbox

    @property
    def audit(self) -> AuditLog:
        return self._inner.audit

    @property
    def idempotency(self) -> IdempotencyStore:
        return self._inner.idempotency

    async def __aenter__(self) -> Self:
        await self._inner.__aenter__()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self._inner.__aexit__(exc_type, exc, traceback)

    async def commit(self) -> None:
        raise ConnectionError("database down")

    async def rollback(self) -> None:
        await self._inner.rollback()
