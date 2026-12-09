"""Consumes the three notification-service queues declared in message-broker/definitions.json:
appointment events, doctor absences and created reports.

Delivery rules (docs/messaging/architecture.md section 6):
- ack only after the database commit
- duplicates are detected by event_id, out-of-order events by aggregate_version
- invalid messages are rejected straight to the dead-letter queue
- transient failures (database, user-auth-service) are requeued; RabbitMQ dead-letters the
  message after 3 deliveries (x-delivery-limit on the quorum queue)"""

import asyncio
import enum
import logging

import aio_pika
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection
from pydantic import ValidationError

from app.config import Settings
from app.events import EventEnvelope, event_kind
from app.service import NotificationService

log = logging.getLogger(__name__)


class Outcome(str, enum.Enum):
    ACK = "ack"
    IGNORED = "ignored"  # an event this service has no use for, or a duplicate
    REJECT = "reject"  # permanent: malformed message -> DLQ
    RETRY = "retry"  # transient: requeue


async def process_message(service: NotificationService, body: bytes, routing_key: str | None) -> Outcome:
    try:
        env = EventEnvelope.model_validate_json(body)
    except ValidationError as e:
        log.error("rejecting invalid envelope (routing key %s): %s", routing_key, e)
        return Outcome.REJECT
    kind = event_kind(routing_key, env.event_type)
    if kind is None:
        log.info("ignoring %s (%s): not used by this service", env.event_type, env.event_id)
        return Outcome.IGNORED
    try:
        applied = await service.handle(kind, env)
    except ValidationError as e:
        log.error("rejecting %s (%s), invalid payload: %s", env.event_type, env.event_id, e)
        return Outcome.REJECT
    except Exception:
        log.exception("failed to process %s (%s), will retry", env.event_type, env.event_id)
        return Outcome.RETRY
    if applied:
        log.info("processed %s (%s) for %s", env.event_type, env.event_id, env.aggregate_id)
    return Outcome.ACK if applied else Outcome.IGNORED


class EventConsumer:
    def __init__(self, service: NotificationService, settings: Settings):
        self.service = service
        self.s = settings
        self.connection: AbstractRobustConnection | None = None

    @property
    def connected(self) -> bool:
        return self.connection is not None and self.connection.connected.is_set()

    async def handle(self, message: AbstractIncomingMessage) -> None:
        outcome = await process_message(self.service, message.body, message.routing_key)
        if outcome == Outcome.REJECT:
            await message.reject(requeue=False)
        elif outcome == Outcome.RETRY:
            attempt = int((message.headers or {}).get("x-delivery-count", 0) or 0)
            await asyncio.sleep(min(2 ** attempt, 10))  # back off before the next attempt
            await message.nack(requeue=True)
        else:
            await message.ack()

    async def run(self) -> None:
        """Connect (retrying until the broker is up) and consume; the robust connection then
        restores the consumers by itself after a broker restart."""
        while True:
            try:
                self.connection = await aio_pika.connect_robust(self.s.rabbitmq_url)
                channel = await self.connection.channel()
                await channel.set_qos(prefetch_count=self.s.rabbitmq_prefetch)
                for name in self.s.queues:
                    # passive: the queue must already exist (message-broker/definitions.json)
                    queue = await channel.declare_queue(name, passive=True)
                    await queue.consume(self.handle)
                    log.info("consuming from %s", name)
                await asyncio.Future()  # run until cancelled
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("RabbitMQ consumer stopped (%s), reconnecting in 5s", e)
                await self.close()
                await asyncio.sleep(5)

    async def close(self) -> None:
        if self.connection:
            await self.connection.close()
            self.connection = None
