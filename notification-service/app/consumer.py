"""Consumes the notification-service queues declared in message-broker/definitions.json.

- ack only after the database commit
- a malformed message is rejected to the dead-letter queue
- a temporary failure (database, user-auth-service) is put back in the queue; RabbitMQ moves
  the message to the dead-letter queue after 3 deliveries (x-delivery-limit)"""

import asyncio
import enum
import logging

import aio_pika
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection
from pydantic import ValidationError

from app.config import Settings
from app.events import EventEnvelope, Kind
from app.service import NotificationService

log = logging.getLogger(__name__)


class Outcome(str, enum.Enum):
    ACK = "ack"        # done, a duplicate, or an event this service does not use
    REJECT = "reject"  # malformed: to the dead-letter queue
    RETRY = "retry"    # temporary failure: back in the queue


async def process_message(service: NotificationService, body: bytes, routing_key: str | None) -> Outcome:
    try:
        env = EventEnvelope.model_validate_json(body)
    except ValidationError as e:
        log.error("rejecting invalid envelope (%s): %s", routing_key, e)
        return Outcome.REJECT
    try:
        kind = Kind(routing_key)
    except ValueError:
        return Outcome.ACK  # e.g. appointment.completed: nothing to send
    try:
        await service.handle(kind, env)
    except ValidationError as e:
        log.error("rejecting %s (%s), invalid payload: %s", routing_key, env.event_id, e)
        return Outcome.REJECT
    except Exception:
        log.exception("failed to process %s (%s), will retry", routing_key, env.event_id)
        return Outcome.RETRY
    return Outcome.ACK


class EventConsumer:
    def __init__(self, service: NotificationService, settings: Settings):
        self.service = service
        self.s = settings
        self.connection: AbstractRobustConnection | None = None

    async def handle(self, message: AbstractIncomingMessage) -> None:
        outcome = await process_message(self.service, message.body, message.routing_key)
        if outcome == Outcome.REJECT:
            await message.reject(requeue=False)
        elif outcome == Outcome.RETRY:
            await asyncio.sleep(5)  # give the failing service time before the next delivery
            await message.nack(requeue=True)
        else:
            await message.ack()

    async def run(self) -> None:
        """Connects (retrying until the broker is up) and consumes until cancelled."""
        while True:
            try:
                self.connection = await aio_pika.connect_robust(self.s.rabbitmq_url)
                channel = await self.connection.channel()
                await channel.set_qos(prefetch_count=10)
                for name in (self.s.appointment_queue, self.s.doctor_absence_queue):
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
