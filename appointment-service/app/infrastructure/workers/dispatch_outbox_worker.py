
import logging
import os
import time

from app.infrastructure.messaging.outbox_dispatcher import (
    OutboxDispatcher,
)
from app.infrastructure.messaging.rabbitmq_publisher import (
    RabbitMQPublisher,
)
from app.infrastructure.persistence.config import RABBITMQ_URL


logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = float(
    os.getenv("OUTBOX_POLL_INTERVAL_SECONDS", "2")
)


def run_outbox_job() -> int:
    """Dispatch one batch of pending outbox events."""

    publisher = RabbitMQPublisher(RABBITMQ_URL)

    try:
        dispatcher = OutboxDispatcher(publisher)
        published_count = dispatcher.dispatch_once()

        logger.info(
            "Outbox dispatch completed. Published events: %s",
            published_count,
        )

        return published_count

    except Exception:
        logger.exception("Outbox dispatch job failed.")
        raise

    finally:
        publisher.close()


def main() -> None:
    """Continuously dispatch pending outbox events."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    logger.info("Starting appointment outbox dispatcher.")

    while True:
        try:
            run_outbox_job()
        except Exception:
            logger.exception(
                "Outbox worker iteration failed; will retry."
            )

        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
