
"""Transactional outbox relay with deduplication and retries (docs/messaging/reliability.md 3)."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infrastructure.messaging.routing import PUBLISHED_EVENTS, contract_for
from src.infrastructure.persistence.models import OutboxEventModel, ProcessedEventModel

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OutboundMessage:
    message_id: UUID
    exchange: str
    routing_key: str
    payload: dict[str, Any]
    headers: dict[str, str]
    occurred_at: datetime
    event_version: int
    # AMQP `correlation_id` and `type` properties (docs/messaging/conventions.md section 7).
    correlation_id: str | None = None
    event_type: str | None = None


# The envelope's `producer` (shared/events/schemas/common/event-envelope.schema.json).
PRODUCER = "user-auth-service"


class MessagePublisher(Protocol):
    async def publish(self, message: OutboundMessage) -> None: ...


@dataclass(frozen=True, slots=True)
class RelayConfig:
    exchange: str = "clinilink.events"
    dlx_exchange: str = "clinilink.dlx"
    batch_size: int = 50
    max_attempts: int = 5
    retry_base_delay_seconds: float = 0.5
    retry_max_delay_seconds: float = 10.0
    consumer_name: str = "user-auth-outbox-relay"


class AioPikaPublisher:
    """Async AMQP publisher using aio-pika against pre-declared exchanges."""

    def __init__(self, amqp_url: str) -> None:
        self._amqp_url = amqp_url
        self._connection: Any = None
        self._channel: Any = None

    async def connect(self) -> None:
        import aio_pika  # type: ignore[import-not-found]

        if self._connection is None or self._connection.is_closed:
            self._connection = await aio_pika.connect_robust(self._amqp_url)
            # docs/messaging/reliability.md 3.2-3.3: wait for the broker's confirm, and treat a
            # message returned as unroutable (publish is mandatory) as a failure, never as sent.
            self._channel = await self._connection.channel(
                publisher_confirms=True,
                on_return_raises=True,
            )

    async def close(self) -> None:
        if self._channel is not None and not self._channel.is_closed:
            await self._channel.close()

        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()

        self._channel = None
        self._connection = None

    async def publish(self, message: OutboundMessage) -> None:
        import aio_pika

        await self.connect()

        exchange = await self._channel.get_exchange(
            message.exchange,
            ensure=False,
        )

        body = json.dumps(
            message.payload,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")

        amqp_message = aio_pika.Message(
            body=body,
            message_id=str(message.message_id),
            correlation_id=message.correlation_id,
            type=message.event_type,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            timestamp=message.occurred_at,
            headers=message.headers,
        )

        await exchange.publish(
            amqp_message,
            routing_key=message.routing_key,
        )


class OutboxRelay:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        publisher: MessagePublisher,
        config: RelayConfig | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._publisher = publisher
        self._config = config or RelayConfig()

    async def _claim_unseen(
        self,
        session: AsyncSession,
        event_id: UUID,
    ) -> bool:
        """Return True the first time event_id is seen by this relay consumer."""

        stmt = (
            pg_insert(ProcessedEventModel)
            .values(
                consumer=self._config.consumer_name,
                event_id=event_id,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    ProcessedEventModel.consumer,
                    ProcessedEventModel.event_id,
                ]
            )
            .returning(ProcessedEventModel.event_id)
        )

        inserted_id = (
            await session.execute(stmt)
        ).scalar_one_or_none()

        return inserted_id is not None

    def _build_headers(
        self,
        row: OutboxEventModel,
    ) -> dict[str, str]:
        # Headers carry tracing metadata only; business data is in the envelope
        # (docs/messaging/conventions.md section 7).
        headers: dict[str, str] = {}

        if row.correlation_id:
            headers["X-Correlation-ID"] = row.correlation_id

        return headers

    def _build_envelope(
        self,
        row: OutboxEventModel,
    ) -> dict[str, Any]:
        """The common event envelope (docs/messaging/conventions.md section 4), carrying the
        contract's event_type and payload (shared/events/schemas), not the domain event's."""
        contract = contract_for(row.event_type)
        return {
            "event_id": str(row.id),
            "event_type": contract.event_type,
            "event_version": row.event_version,
            "aggregate_id": str(row.aggregate_id),
            "aggregate_version": row.aggregate_version,
            "occurred_at": row.occurred_at.isoformat(),
            # Required by the envelope; an event written without a request gets its own ID.
            "correlation_id": row.correlation_id or str(row.id),
            "producer": PRODUCER,
            "payload": contract.payload(row.payload),
        }

    async def publish_batch(
        self,
        now: datetime | None = None,
    ) -> int:
        current_time = now or datetime.now(UTC)
        published_count = 0
        backoff_delays: list[float] = []

        async with self._session_factory() as session, session.begin():
            stmt = (
                select(OutboxEventModel)
                .where(
                    OutboxEventModel.published_at.is_(None),
                    OutboxEventModel.attempts < self._config.max_attempts,
                    # Only events with a published contract; the others stay in the outbox.
                    OutboxEventModel.event_type.in_(PUBLISHED_EVENTS),
                )
                .order_by(OutboxEventModel.created_at.asc())
                .limit(self._config.batch_size)
                .with_for_update(skip_locked=True)
            )

            rows = list(
                (await session.execute(stmt)).scalars().all()
            )

            for row in rows:
                next_attempt = row.attempts + 1
                headers = self._build_headers(row)
                envelope = self._build_envelope(row)

                msg = OutboundMessage(
                    message_id=row.id,
                    exchange=self._config.exchange,
                    routing_key=contract_for(row.event_type).routing_key,
                    payload=envelope,
                    headers=headers,
                    occurred_at=row.occurred_at,
                    event_version=row.event_version,
                    correlation_id=envelope["correlation_id"],
                    event_type=envelope["event_type"],
                )

                try:
                    # The claim and the publish share a savepoint: if the publish fails, the
                    # claim is rolled back too, so the next attempt publishes instead of
                    # skipping the event.
                    async with session.begin_nested():
                        is_new = await self._claim_unseen(session, row.id)
                        if is_new:
                            await self._publisher.publish(msg)

                except Exception as exc:
                    error_text = str(exc)[:1000]
                    exhausted = next_attempt >= self._config.max_attempts

                    # A failed event is never marked published: the row keeps
                    # published_at NULL and its error (conventions: keep the outbox row).
                    await session.execute(
                        update(OutboxEventModel)
                        .where(OutboxEventModel.id == row.id)
                        .values(
                            attempts=next_attempt,
                            last_error=error_text,
                        )
                    )

                    if exhausted:
                        logger.error(
                            "outbox event_id=%s (%s) failed %s times; it stays unpublished "
                            "and is no longer retried: %s",
                            row.id,
                            row.event_type,
                            next_attempt,
                            error_text,
                        )

                    else:
                        logger.warning(
                            "publishing outbox event_id=%s failed (attempt %s): %s",
                            row.id,
                            next_attempt,
                            error_text,
                        )

                        delay = min(
                            self._config.retry_base_delay_seconds
                            * (2 ** (next_attempt - 1)),
                            self._config.retry_max_delay_seconds,
                        )

                        backoff_delays.append(delay)

                else:
                    await session.execute(
                        update(OutboxEventModel)
                        .where(OutboxEventModel.id == row.id)
                        .values(
                            published_at=current_time,
                            attempts=next_attempt,
                            last_error=None,
                        )
                    )

                    published_count += 1

        if backoff_delays and published_count == 0:
            await asyncio.sleep(min(backoff_delays))

        return published_count

    async def run_forever(
        self,
        poll_interval_seconds: float = 1.0,
    ) -> None:
        while True:
            count = await self.publish_batch()

            if count == 0:
                await asyncio.sleep(poll_interval_seconds)
