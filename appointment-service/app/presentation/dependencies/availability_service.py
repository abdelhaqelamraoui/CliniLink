
from app.application.interfaces.availability_service import AvailabilityService
from app.infrastructure.external_services.ms2_availability_client import (
    MS2AvailabilityClient,
)
from app.infrastructure.persistence.config import (
    MS2_BASE_URL,
    MS2_TIMEOUT_SECONDS,
    MS3_TO_MS2_INTERNAL_TOKEN,
)


def get_availability_service() -> AvailabilityService:
    """Provide the authenticated MS2 availability HTTP client."""

    return MS2AvailabilityClient(
        base_url=MS2_BASE_URL,
        internal_token=MS3_TO_MS2_INTERNAL_TOKEN,
        timeout=MS2_TIMEOUT_SECONDS,
    )
