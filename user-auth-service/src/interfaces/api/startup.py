"""Work the API does once after it starts, in the background."""

from __future__ import annotations

import asyncio
import logging

from src.application.reconciliation import reconcile_identity
from src.interfaces.api.dependencies import Container

logger = logging.getLogger(__name__)

# Keycloak may still be starting when MS1 is: try again a few times before giving up.
_ATTEMPTS = 5
_RETRY_DELAY_SECONDS = 15.0


async def reconcile_on_startup(
    container: Container,
    *,
    attempts: int = _ATTEMPTS,
    retry_delay_seconds: float = _RETRY_DELAY_SECONDS,
) -> None:
    """Repair Keycloak drift (enabled, role, name) left by failed syncs or older versions.

    Never raises: a failure is logged and the API keeps serving.
    """
    if container.identity is None:
        return
    for attempt in range(1, attempts + 1):
        try:
            report = await reconcile_identity(container.uow_factory, container.identity)
        except Exception:
            logger.exception("identity reconciliation failed")
            return
        if not report.aborted:
            repaired = report.enabled_fixed + report.roles_fixed + report.names_fixed
            # Drift is worth seeing in the container log (uvicorn shows WARNING and above).
            drifted = repaired or report.missing_in_identity_provider
            level = logging.WARNING if drifted else logging.INFO
            logger.log(
                level,
                "identity reconciliation: checked=%d enabled_fixed=%d roles_fixed=%d "
                "names_fixed=%d missing_in_keycloak=%s",
                report.checked,
                report.enabled_fixed,
                report.roles_fixed,
                report.names_fixed,
                ",".join(str(user_id) for user_id in report.missing_in_identity_provider) or "-",
            )
            return
        if attempt < attempts:
            logger.warning(
                "identity reconciliation: Keycloak unavailable (attempt %d of %d), retrying",
                attempt,
                attempts,
            )
            await asyncio.sleep(retry_delay_seconds)
    logger.error("identity reconciliation: Keycloak unavailable, gave up until the next start")
