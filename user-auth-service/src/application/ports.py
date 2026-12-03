"""Application-layer ports: unit of work, outbox writer, audit log, idempotency store."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from types import TracebackType
from typing import Any, Protocol, Self
from uuid import UUID

from src.application.idempotency import IdempotencyDecision
from src.domain.events import DomainEvent
from src.domain.repositories import (
    RoleRepository,
    StaffAssignmentRepository,
    UserAccountRepository,
)


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One append-only audit record. ``details`` must never contain personal data."""

    occurred_at: datetime
    actor_id: UUID
    action: str
    target_type: str | None = None
    target_id: UUID | None = None
    correlation_id: str | None = None
    details: Mapping[str, Any] = field(default_factory=dict)


class OutboxWriter(Protocol):
    async def add(self, events: Sequence[DomainEvent], *, correlation_id: str | None) -> None:
        """Store events in the same transaction as the business change."""
        ...


class AuditLog(Protocol):
    async def append(self, entry: AuditEntry) -> None: ...


class IdempotencyStore(Protocol):
    async def begin(
        self,
        *,
        actor_id: UUID,
        key: UUID,
        method: str,
        path: str,
        fingerprint: str,
        now: datetime,
        ttl_seconds: int,
        in_progress_timeout_seconds: int,
    ) -> IdempotencyDecision:
        """Claim the key. Commit right after, so concurrent duplicates see the claim."""
        ...

    async def complete(
        self, *, actor_id: UUID, key: UUID, status: int, body: Mapping[str, Any]
    ) -> None: ...

    async def release(self, *, actor_id: UUID, key: UUID) -> None:
        """Forget an IN_PROGRESS claim (the request failed). Completed records are kept."""
        ...


class UnitOfWork(Protocol):
    """One transaction. Leaving the block without ``commit()`` rolls everything back."""

    @property
    def users(self) -> UserAccountRepository: ...

    @property
    def staff_assignments(self) -> StaffAssignmentRepository: ...

    @property
    def roles(self) -> RoleRepository: ...

    @property
    def outbox(self) -> OutboxWriter: ...

    @property
    def audit(self) -> AuditLog: ...

    @property
    def idempotency(self) -> IdempotencyStore: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
