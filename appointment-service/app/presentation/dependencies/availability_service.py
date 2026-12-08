
from app.application.interfaces.availability_service import AvailabilityService


def get_availability_service() -> AvailabilityService:
    """Provide the MS2 availability service implementation."""

    raise NotImplementedError(
        "The MS2 availability adapter has not been implemented yet"
    )
