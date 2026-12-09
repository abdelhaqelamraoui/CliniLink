from functools import lru_cache

from app.application.interfaces.availability_service import AvailabilityService
from app.config import get_settings
from app.infrastructure.external_services.doctor_availability_client import (
    HttpAvailabilityService,
)


@lru_cache
def get_availability_service() -> AvailabilityService:
    """One HTTP client (and one cached service token) for the whole process."""
    return HttpAvailabilityService(get_settings())
