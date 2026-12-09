from app.application.interfaces.doctor_profile_service import (
    DoctorProfileService,
)
from app.infrastructure.external_services.ms2_doctor_profile_client import (
    MS2DoctorProfileClient,
)
from app.infrastructure.persistence.config import (
    MS2_BASE_URL,
    MS2_TIMEOUT_SECONDS,
    MS3_TO_MS2_INTERNAL_TOKEN,
)


def get_doctor_profile_service() -> DoctorProfileService:
    """Provide the MS2 doctor profile HTTP client."""

    return MS2DoctorProfileClient(
        base_url=MS2_BASE_URL,
        internal_token=MS3_TO_MS2_INTERNAL_TOKEN,
        timeout=MS2_TIMEOUT_SECONDS,
    )