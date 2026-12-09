import logging
import math
import os
import signal
from threading import Event
from types import FrameType

from app.infrastructure.messaging.outbox_dispatcher import (
    OutboxDispatcher,
)
from app.infrastructure.messaging.rabbitmq_publisher import (
    RabbitMQPublisher,
)
from app.infrastructure.persistence.config import RABBITMQ_URL


logger = logging.getLogger(__name__)

DEFAULT_POLL_INTERVAL_SECONDS = 2.0
_shutdown_event = Event()


def _read_poll_interval(raw_value: str | None = None) -> float:
    """Read and validate the worker polling interval."""

    if raw_value is None:
        raw_value = os.getenv(
            "OUTBOX_POLL_INTERVAL_SECONDS",
            str(DEFAULT_POLL_INTERVAL_SECONDS),
        )

    try:
        interval = float(raw_value)
    except ValueError as exc:
        raise ValueError(
            "OUTBOX_POLL_INTERVAL_SECONDS must be a valid number"
        ) from exc

    if not math.isfinite(interval) or interval <= 0:
        raise ValueError(
            "OUTBOX_POLL_INTERVAL_SECONDS must be greater than zero"
        )

    return interval


POLL_INTERVAL_SECONDS = _read_poll_interval()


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
    finally:
        publisher.close()


def _handle_shutdown(
    signum: int,
    frame: FrameType | None,
) -> None:
    """Request a graceful worker shutdown."""

    del frame
    logger.info(
        "Received shutdown signal %s. Finishing the current operation.",
        signum,
    )
    _shutdown_event.set()


def main() -> None:
    """Continuously dispatch pending events until shutdown is requested."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    _shutdown_event.clear()

    logger.info(
        "Starting appointment outbox dispatcher. Poll interval: %s seconds.",
        POLL_INTERVAL_SECONDS,
    )

    while not _shutdown_event.is_set():
        try:
            run_outbox_job()
        except Exception:
            logger.exception("Outbox worker iteration failed; will retry.")

        _shutdown_event.wait(POLL_INTERVAL_SECONDS)

    logger.info("Appointment outbox dispatcher stopped gracefully.")


if __name__ == "__main__":
    main()
