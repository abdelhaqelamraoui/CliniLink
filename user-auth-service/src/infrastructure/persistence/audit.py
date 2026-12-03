from __future__ import annotations

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.ports import AuditEntry
from src.infrastructure.persistence.models import AdminAuditLogModel


class SqlAlchemyAuditLog:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(self, entry: AuditEntry) -> None:
        await self._session.execute(
            insert(AdminAuditLogModel).values(
                occurred_at=entry.occurred_at,
                actor_id=entry.actor_id,
                action=entry.action,
                target_type=entry.target_type,
                target_id=entry.target_id,
                correlation_id=entry.correlation_id,
                details=dict(entry.details),
            )
        )
        await self._session.flush()
