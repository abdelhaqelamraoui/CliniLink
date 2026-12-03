"""SQLAlchemy unit of work: one session, one transaction, shared by all repositories."""

from __future__ import annotations

from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.application.ports import AuditLog, IdempotencyStore, OutboxWriter
from src.domain.repositories import (
    RoleRepository,
    StaffAssignmentRepository,
    UserAccountRepository,
)
from src.infrastructure.persistence.audit import SqlAlchemyAuditLog
from src.infrastructure.persistence.idempotency import SqlAlchemyIdempotencyStore
from src.infrastructure.persistence.outbox import SqlAlchemyOutboxWriter
from src.infrastructure.persistence.role_repository import SqlAlchemyRoleRepository
from src.infrastructure.persistence.staff_assignment_repository import (
    SqlAlchemyStaffAssignmentRepository,
)
from src.infrastructure.persistence.user_repository import SqlAlchemyUserAccountRepository

_NOT_ENTERED = "the unit of work must be used inside 'async with'"


class SqlAlchemyUnitOfWork:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None
        self._users: UserAccountRepository | None = None
        self._staff_assignments: StaffAssignmentRepository | None = None
        self._roles: RoleRepository | None = None
        self._outbox: OutboxWriter | None = None
        self._audit: AuditLog | None = None
        self._idempotency: IdempotencyStore | None = None

    async def __aenter__(self) -> Self:
        session = self._session_factory()
        self._session = session
        self._users = SqlAlchemyUserAccountRepository(session)
        self._staff_assignments = SqlAlchemyStaffAssignmentRepository(session)
        self._roles = SqlAlchemyRoleRepository(session)
        self._outbox = SqlAlchemyOutboxWriter(session)
        self._audit = SqlAlchemyAuditLog(session)
        self._idempotency = SqlAlchemyIdempotencyStore(session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        session = self._require_session()
        try:
            # close() rolls back anything that was not committed explicitly.
            await session.close()
        finally:
            self._session = None
            self._users = None
            self._staff_assignments = None
            self._roles = None
            self._outbox = None
            self._audit = None
            self._idempotency = None

    @property
    def users(self) -> UserAccountRepository:
        if self._users is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._users

    @property
    def staff_assignments(self) -> StaffAssignmentRepository:
        if self._staff_assignments is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._staff_assignments

    @property
    def roles(self) -> RoleRepository:
        if self._roles is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._roles

    @property
    def outbox(self) -> OutboxWriter:
        if self._outbox is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._outbox

    @property
    def audit(self) -> AuditLog:
        if self._audit is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._audit

    @property
    def idempotency(self) -> IdempotencyStore:
        if self._idempotency is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._idempotency

    async def commit(self) -> None:
        await self._require_session().commit()

    async def rollback(self) -> None:
        await self._require_session().rollback()

    def _require_session(self) -> AsyncSession:
        if self._session is None:
            raise RuntimeError(_NOT_ENTERED)
        return self._session
