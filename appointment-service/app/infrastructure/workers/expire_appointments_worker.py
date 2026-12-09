
import logging
from datetime import datetime, timezone

from app.application.use_cases.expire_appointments import (
    ExpireAppointmentsUseCase,
)
from app.infrastructure.persistence.database import SessionLocal
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
)


logger = logging.getLogger(__name__)


def run_expiration_job() -> int:
    """Execute one appointment expiration job."""

    session = SessionLocal()

    try:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        use_case = ExpireAppointmentsUseCase(unit_of_work)

        now = datetime.now(timezone.utc)
        expired_count = use_case.execute(now)

        logger.info(
            "Appointment expiration job completed. Expired appointments: %s",
            expired_count,
        )

        return expired_count

    except Exception:
        logger.exception("Appointment expiration job failed.")
        raise

    finally:
        session.close()


def main() -> None:
    """Run the expiration job as a standalone process."""

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    run_expiration_job()


if __name__ == "__main__":
    main()
