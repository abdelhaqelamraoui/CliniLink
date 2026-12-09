import json
from collections.abc import Mapping
from typing import Any

import pika
from pika.exceptions import AMQPError

from app.application.ports.event_publisher import EventPublisher
from app.infrastructure.persistence.settings import get_settings


class RabbitMQEventPublisher(EventPublisher):
    """Publish persistent event messages through RabbitMQ."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def publish(
        self,
        envelope: Mapping[str, object],
        routing_key: str,
    ) -> None:
        connection: Any = None

        try:
            parameters = pika.URLParameters(self.settings.rabbitmq_url)
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()

            channel.exchange_declare(
                exchange=self.settings.rabbitmq_exchange,
                exchange_type="topic",
                durable=True,
            )
            channel.confirm_delivery()

            message = json.dumps(dict(envelope), separators=(",", ":"))
            properties = pika.BasicProperties(
                content_type="application/json",
                delivery_mode=2,
                message_id=str(envelope["event_id"]),
                correlation_id=str(envelope["correlation_id"]),
            )

            confirmed = channel.basic_publish(
                exchange=self.settings.rabbitmq_exchange,
                routing_key=routing_key,
                body=message,
                properties=properties,
                mandatory=True,
            )

            if confirmed is False:
                raise RuntimeError("RabbitMQ did not confirm the event message.")

        except (AMQPError, OSError) as exc:
            raise RuntimeError("Failed to publish event to RabbitMQ.") from exc
        finally:
            if connection is not None and connection.is_open:
                connection.close()
