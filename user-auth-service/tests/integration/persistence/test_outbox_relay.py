"""OutboxRelay against a real PostgreSQL: publish, failure, retry and exhaustion."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.application.ports import UnitOfWork
from src.infrastructure.messaging.relay import OutboundMessage, OutboxRelay, RelayConfig
from tests.integration.persistence.helpers import new_account

pytestmark = pytest.mark.integration

NewUow = Callable[[], UnitOfWork]

ENVELOPE_FIELDS = {
    "event_id",
    "event_type",
    "event_version",
    "aggregate_id",
    "aggregate_version",
    "occurred_at",
    "correlation_id",
    "producer",
    "payload",
}


class FlakyPublisher:
    """Fails the first `fail_times` publishes, then records every message."""

    def __init__(self, *, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.calls = 0
        self.messages: list[OutboundMessage] = []

    async def publish(self, message: OutboundMessage) -> None:
        self.calls += 1
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("broker unavailable")
        self.messages.append(message)


def make_relay(
    session_factory: async_sessionmaker[AsyncSession],
    publisher: FlakyPublisher,
    *,
    max_attempts: int = 5,
) -> OutboxRelay:
    return OutboxRelay(
        session_factory=session_factory,
        publisher=publisher,
        config=RelayConfig(max_attempts=max_attempts, retry_base_delay_seconds=0.001),
    )


async def store_created_account(new_uow: NewUow) -> UUID:
    account = new_account()
    async with new_uow() as uow:
        await uow.users.save(account)
        await uow.outbox.add(account.pull_events(), correlation_id="corr-relay")
        await uow.commit()
    return account.id


async def outbox_state(engine: AsyncEngine) -> tuple[bool, int, str | None]:
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                sa.text("SELECT published_at IS NOT NULL, attempts, last_error FROM outbox_events")
            )
        ).one()
    return row[0], row[1], row[2]


async def claim_count(engine: AsyncEngine) -> int:
    async with engine.connect() as connection:
        return (
            await connection.execute(sa.text("SELECT count(*) FROM processed_events"))
        ).scalar_one()


async def test_publishes_the_envelope_and_marks_the_row_published(
    new_uow: NewUow,
    session_factory: async_sessionmaker[AsyncSession],
    engine: AsyncEngine,
) -> None:
    user_id = await store_created_account(new_uow)
    publisher = FlakyPublisher()

    assert await make_relay(session_factory, publisher).publish_batch() == 1

    assert await outbox_state(engine) == (True, 1, None)
    [message] = publisher.messages
    assert message.exchange == "clinilink.events"
    assert message.routing_key == "user.account.created"
    assert message.correlation_id == "corr-relay"
    assert message.event_type == "UserAccountCreated"
    envelope = message.payload
    assert set(envelope) == ENVELOPE_FIELDS
    assert envelope["event_id"] == str(message.message_id)
    assert envelope["event_type"] == "UserAccountCreated"
    assert envelope["aggregate_id"] == str(user_id)
    assert envelope["aggregate_version"] == 1
    assert envelope["producer"] == "user-auth-service"
    assert envelope["correlation_id"] == "corr-relay"
    assert envelope["payload"]["user_id"] == str(user_id)


async def test_a_failed_publish_is_not_marked_published_and_is_retried(
    new_uow: NewUow,
    session_factory: async_sessionmaker[AsyncSession],
    engine: AsyncEngine,
) -> None:
    await store_created_account(new_uow)
    publisher = FlakyPublisher(fail_times=1)
    relay = make_relay(session_factory, publisher)

    assert await relay.publish_batch() == 0
    published, attempts, last_error = await outbox_state(engine)
    assert (published, attempts) == (False, 1)
    assert last_error == "broker unavailable"
    assert await claim_count(engine) == 0  # the claim was rolled back with the failed publish

    # The retry really publishes (it used to skip the publish and mark the row published).
    assert await relay.publish_batch() == 1
    assert await outbox_state(engine) == (True, 2, None)
    assert publisher.calls == 2
    assert len(publisher.messages) == 1


async def test_an_event_that_keeps_failing_is_never_marked_published(
    new_uow: NewUow,
    session_factory: async_sessionmaker[AsyncSession],
    engine: AsyncEngine,
) -> None:
    await store_created_account(new_uow)
    publisher = FlakyPublisher(fail_times=100)
    relay = make_relay(session_factory, publisher, max_attempts=2)

    assert await relay.publish_batch() == 0
    assert await relay.publish_batch() == 0
    assert await outbox_state(engine) == (False, 2, "broker unavailable")

    # Exhausted: no longer picked up, still unpublished, nothing sent anywhere else.
    assert await relay.publish_batch() == 0
    assert publisher.calls == 2
    assert publisher.messages == []
    assert await outbox_state(engine) == (False, 2, "broker unavailable")
