
import logging
import math
import os
import signal
from threading import Event
from types import FrameType
from datetime import datetime, timezone

from app.application.use_cases.expire_appointments import (
    ExpireAppointmentsUseCase,
)
from app.infrastructure.persistence.database import SessionLocal
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
)


logger = logging.getLogger(__name__)

DEFAULT_EXPIRATION_INTERVAL_SECONDS = 60.0
_shutdown_event = Event()


def _read_expiration_interval(
    raw_value: str | None = None,
) -> float:
    """Read and validate the expiration worker interval."""

    if raw_value is None:
        raw_value = os.getenv(
            "APPOINTMENT_EXPIRATION_INTERVAL_SECONDS",
            str(DEFAULT_EXPIRATION_INTERVAL_SECONDS),
        )

    try:
        interval = float(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "APPOINTMENT_EXPIRATION_INTERVAL_SECONDS "
            "must be a valid number"
        ) from exc

    if not math.isfinite(interval) or interval <= 0:
        raise ValueError(
            "APPOINTMENT_EXPIRATION_INTERVAL_SECONDS "
            "must be greater than zero"
        )

    return interval


EXPIRATION_INTERVAL_SECONDS = _read_expiration_interval()


def run_expiration_job() -> int:
    """Execute one appointment expiration job."""

    session = SessionLocal()

    try:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        use_case = ExpireAppointmentsUseCase(unit_of_work)

        expired_count = use_case.execute(datetime.now(timezone.utc))

        logger.info(
            "Appointment expiration job completed. "
            "Expired appointments: %s",
            expired_count,
        )

        return expired_count

    except Exception:
        logger.exception("Appointment expiration job failed.")
        raise

    finally:
        session.close()


def _handle_shutdown(
    signum: int,
    frame: FrameType | None,
) -> None:
    """Request a graceful worker shutdown."""

    del frame
    logger.info(
        "Received shutdown signal %s. "
        "Finishing the current operation.",
        signum,
    )
    _shutdown_event.set()


def main() -> None:
    """Continuously expire overdue appointments until shutdown."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    signal.signal(signal.SIGINT, _handle_shutdown)
    signal.signal(signal.SIGTERM, _handle_shutdown)

    _shutdown_event.clear()

    logger.info(
        "Starting appointment expiration worker. "
        "Interval: %s seconds.",
        EXPIRATION_INTERVAL_SECONDS,
    )

    while not _shutdown_event.is_set():
        try:
            run_expiration_job()
        except Exception:
            logger.exception(
                "Expiration worker iteration failed; will retry."
            )

        _shutdown_event.wait(EXPIRATION_INTERVAL_SECONDS)

    logger.info("Appointment expiration worker stopped gracefully.")


if __name__ == "__main__":
    main()
