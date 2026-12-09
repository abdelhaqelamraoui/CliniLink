"""The periodic job: late auto-cancellation and expiry (see
ExpireAppointmentsUseCase).

Several replicas may run it: each appointment is locked (FOR UPDATE) and re-checked
before it changes, so none is changed twice.
"""

import asyncio
import logging

from app.application.use_cases.expire_appointments import ExpireAppointmentsUseCase
from app.config import Settings
from app.infrastructure.persistence.database import SessionLocal
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork

log = logging.getLogger(__name__)


def run_once(settings: Settings) -> int:
    session = SessionLocal()
    try:
        return ExpireAppointmentsUseCase(
            SqlAlchemyUnitOfWork(session), settings.policy()
        ).execute()
    finally:
        session.close()


async def run_jobs(settings: Settings) -> None:
    while True:
        try:
            changed = await asyncio.to_thread(run_once, settings)
            if changed:
                log.info("late/expiry job: %s appointments changed", changed)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("late/expiry job failed")
        await asyncio.sleep(settings.jobs_interval_seconds)
