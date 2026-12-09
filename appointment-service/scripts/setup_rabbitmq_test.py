import pika

from app.infrastructure.persistence.config import RABBITMQ_URL
from app.infrastructure.messaging.rabbitmq_publisher import (
    EXCHANGE_NAME,
    DEAD_LETTER_EXCHANGE_NAME,
)

MAIN_QUEUE = "appointment-events-test"
DEAD_LETTER_QUEUE = "appointment-events-dlq-test"


def main() -> None:
    parameters = pika.URLParameters(RABBITMQ_URL)

    connection = pika.BlockingConnection(parameters)
    try:
        channel = connection.channel()

        # Exchanges used by the appointment-service publisher.
        channel.exchange_declare(
            exchange=EXCHANGE_NAME,
            exchange_type="topic",
            durable=True,
        )
        channel.exchange_declare(
            exchange=DEAD_LETTER_EXCHANGE_NAME,
            exchange_type="topic",
            durable=True,
        )

        # Temporary queues for local integration testing.
        channel.queue_declare(queue=MAIN_QUEUE, durable=True)
        channel.queue_declare(queue=DEAD_LETTER_QUEUE, durable=True)

        # Normal appointment events.
        channel.queue_bind(
            exchange=EXCHANGE_NAME,
            queue=MAIN_QUEUE,
            routing_key="appointment.*",
        )

        # Capture events sent to the dead-letter exchange.
        channel.queue_bind(
            exchange=DEAD_LETTER_EXCHANGE_NAME,
            queue=DEAD_LETTER_QUEUE,
            routing_key="#",
        )

        print("RabbitMQ test topology configured successfully.")
        print(f"Main queue: {MAIN_QUEUE}")
        print(f"Dead-letter queue: {DEAD_LETTER_QUEUE}")

    finally:
        connection.close()


if __name__ == "__main__":
    main()