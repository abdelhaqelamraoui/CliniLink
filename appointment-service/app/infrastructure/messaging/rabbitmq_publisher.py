
import json
import logging
from datetime import datetime, timezone
from typing import Any

import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import (
    AMQPConnectionError,
    NackError,
    UnroutableError,
)

from app.application.dto.outbox_event import OutboxEvent


logger = logging.getLogger(__name__)

EXCHANGE_NAME = "clinilink.events"
DEAD_LETTER_EXCHANGE_NAME = "clinilink.events.dlx"


class RabbitMQPublisher:
    """Publish appointment events to durable RabbitMQ topic exchanges."""

    def __init__(self, url: str) -> None:
        if not url:
            raise ValueError("RabbitMQ URL must not be empty")

        self.url = url
        self.connection: pika.BlockingConnection | None = None
        self.channel: BlockingChannel | None = None

    def connect(self) -> None:
        if self.connection and self.connection.is_open:
            return

        parameters = pika.URLParameters(self.url)
        self.connection = pika.BlockingConnection(parameters)
        self.channel = self.connection.channel()

        self.channel.exchange_declare(
            exchange=EXCHANGE_NAME,
            exchange_type="topic",
            durable=True,
        )
        self.channel.exchange_declare(
            exchange=DEAD_LETTER_EXCHANGE_NAME,
            exchange_type="topic",
            durable=True,
        )

        self.channel.confirm_delivery()
        logger.info("Connected to RabbitMQ.")

    @staticmethod
    def _routing_key(event_type: str) -> str:
        if not event_type:
            raise ValueError("Event type must not be empty")

        words: list[str] = []
        current_word = ""

        for character in event_type:
            if character.isupper() and current_word:
                words.append(current_word.lower())
                current_word = character
            else:
                current_word += character

        if current_word:
            words.append(current_word.lower())

        return ".".join(words)

    @staticmethod
    def _serialize_event(event: OutboxEvent) -> bytes:
        envelope = {
            "event_id": str(event.event_id),
            "event_type": event.event_type,
            "event_version": event.event_version,
            "aggregate_id": str(event.aggregate_id),
            "aggregate_version": event.aggregate_version,
            "occurred_at": event.occurred_at.astimezone(
                timezone.utc
            ).isoformat(),
            "correlation_id": event.correlation_id,
            "producer": event.producer,
            "payload": event.payload,
        }

        return json.dumps(
            envelope,
            separators=(",", ":"),
            default=lambda value: (
                value.isoformat()
                if isinstance(value, datetime)
                else str(value)
            ),
        ).encode("utf-8")

    def _publish(
        self,
        exchange: str,
        event: OutboxEvent,
        headers: dict[str, Any] | None = None,
    ) -> None:
        if not self.channel or not self.channel.is_open:
            self.connect()

        assert self.channel is not None

        confirmed = self.channel.basic_publish(
            exchange=exchange,
            routing_key=self._routing_key(event.event_type),
            body=self._serialize_event(event),
            properties=pika.BasicProperties(
                content_type="application/json",
                content_encoding="utf-8",
                delivery_mode=pika.DeliveryMode.Persistent,
                message_id=str(event.event_id),
                correlation_id=event.correlation_id,
                timestamp=int(event.occurred_at.timestamp()),
                type=event.event_type,
                app_id=event.producer,
                headers=headers,
            ),
            mandatory=True,
        )

        if confirmed is False:
            raise RuntimeError(
                f"RabbitMQ did not confirm event {event.event_id}"
            )

    def publish(self, event: OutboxEvent) -> None:
        """Publish an event to the main exchange."""
        try:
            self._publish(EXCHANGE_NAME, event)
            logger.info("Published event %s", event.event_id)
        except (NackError, UnroutableError, AMQPConnectionError):
            logger.exception(
                "Could not publish event %s",
                event.event_id,
            )
            raise

    def publish_dead_letter(
        self,
        event: OutboxEvent,
        attempts: int,
        error: str,
    ) -> None:
        """Publish a failed event to the durable dead-letter exchange."""
        try:
            self._publish(
                DEAD_LETTER_EXCHANGE_NAME,
                event,
                headers={
                    "x-publish-attempts": attempts,
                    "x-last-error": error[:1000],
                },
            )
            logger.warning(
                "Published event %s to the dead-letter exchange",
                event.event_id,
            )
        except (NackError, UnroutableError, AMQPConnectionError):
            logger.exception(
                "Could not dead-letter event %s",
                event.event_id,
            )
            raise

    def close(self) -> None:
        if self.connection and self.connection.is_open:
            self.connection.close()

        self.channel = None
        self.connection = None
