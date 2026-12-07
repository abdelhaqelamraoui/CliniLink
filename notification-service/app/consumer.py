"""RabbitMQ consumer: durable queue + dead-letter queue, at-least-once delivery,
idempotent handling (duplicates are detected by eventId in NotificationService)."""

import asyncio
import json
import logging

import aio_pika
from aio_pika.abc import AbstractIncomingMessage, AbstractRobustConnection
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.events import AppointmentEvent, DoctorAbsenceRecorded
from app.service import NotificationService

log = logging.getLogger(__name__)


class EventConsumer:
    def __init__(self, service: NotificationService, settings: Settings):
        self.service = service
        self.s = settings
        self.connection: AbstractRobustConnection | None = None

    async def run(self) -> None:
        """Connect (retrying until the broker is up) and start consuming."""
        while True:
            try:
                self.connection = await aio_pika.connect_robust(self.s.rabbitmq_url)
                break
            except Exception as e:  # broker not reachable yet
                log.warning("RabbitMQ not reachable (%s), retrying in 5s", e)
                await asyncio.sleep(5)

        channel = await self.connection.channel()
        await channel.set_qos(prefetch_count=10)

        events = await channel.declare_exchange(self.s.events_exchange, aio_pika.ExchangeType.TOPIC, durable=True)
        dlx = await channel.declare_exchange(self.s.dead_letter_exchange, aio_pika.ExchangeType.DIRECT, durable=True)

        dlq = await channel.declare_queue(f"{self.s.queue_name}.dlq", durable=True)
        await dlq.bind(dlx, routing_key=self.s.queue_name)

        queue = await channel.declare_queue(self.s.queue_name, durable=True, arguments={
            "x-dead-letter-exchange": self.s.dead_letter_exchange,
            "x-dead-letter-routing-key": self.s.queue_name,
        })
        await queue.bind(events, routing_key=self.s.appointment_routing_key)
        await queue.bind(events, routing_key=self.s.doctor_absence_routing_key)

        await queue.consume(self.handle)
        log.info("consuming %s from exchange %s", self.s.queue_name, self.s.events_exchange)

    async def handle(self, message: AbstractIncomingMessage) -> None:
        try:
            body = json.loads(message.body)
            if message.routing_key == self.s.appointment_routing_key:
                await self.service.on_appointment_event(AppointmentEvent.model_validate(body))
            elif message.routing_key == self.s.doctor_absence_routing_key:
                await self.service.on_doctor_absence(DoctorAbsenceRecorded.model_validate(body))
            else:
                log.warning("unexpected routing key %s", message.routing_key)
            await message.ack()
        except IntegrityError:
            # Another replica processed the same eventId concurrently: it is a duplicate.
            await message.ack()
        except (json.JSONDecodeError, ValidationError) as e:
            log.error("invalid event, sent to DLQ: %s", e)
            await message.reject(requeue=False)
        except Exception:
            # Transient error (e.g. DB down): retry once, then dead-letter.
            log.exception("error handling event")
            await message.reject(requeue=not message.redelivered)

    async def close(self) -> None:
        if self.connection:
            await self.connection.close()
