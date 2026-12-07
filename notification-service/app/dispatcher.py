"""Background loop: sends due notifications (reminders included) and retries failures."""

import asyncio
import logging

from app.service import NotificationService

log = logging.getLogger(__name__)


async def run_dispatcher(service: NotificationService, interval: float, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            sent = await service.dispatch_pending()
            retried = await service.retry_failed()
            if sent or retried:
                log.info("dispatched %s, retried %s", sent, retried)
        except Exception:
            log.exception("dispatcher iteration failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
