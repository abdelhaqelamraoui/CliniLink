from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.application.exceptions.doctor_profile_service_unavailable_error import (
    DoctorProfileServiceUnavailableError,
)
from app.application.interfaces.doctor_profile_service import (
    DoctorProfileService,
)
from app.infrastructure.observability.correlation_context import (
    correlation_id_context,
)


class MS2DoctorProfileClient(DoctorProfileService):
    """HTTP client for retrieving doctor profile information from MS2."""

    def __init__(
        self,
        base_url: str,
        internal_token: str | None,
        timeout: float = 5.0,
    ) -> None:
        if not base_url or not base_url.strip():
            raise ValueError("MS2 base URL must not be empty")

        if timeout <= 0:
            raise ValueError("MS2 timeout must be greater than zero")

        self.base_url = base_url.rstrip("/")
        self.internal_token = internal_token
        self.timeout = timeout

    def get_timezone(self, doctor_id: UUID) -> str:
        """Retrieve and validate the doctor's timezone from MS2."""

        if (
            not self.internal_token
            or len(self.internal_token) < 32
        ):
            raise DoctorProfileServiceUnavailableError(
                "MS3-to-MS2 internal authentication is not configured"
            )

        endpoint = (
            f"{self.base_url}/internal/v1/doctors/"
            f"{doctor_id}/profile"
        )

        correlation_id = correlation_id_context.get() or str(uuid4())

        headers = {
            "Authorization": f"Bearer {self.internal_token}",
            "X-Correlation-ID": correlation_id,
        }

        try:
            response = httpx.get(
                endpoint,
                headers=headers,
                timeout=self.timeout,
            )
            response.raise_for_status()

        except httpx.HTTPError as exc:
            raise DoctorProfileServiceUnavailableError(
                "MS2 doctor profile lookup failed"
            ) from exc

        try:
            payload = response.json()

            if not isinstance(payload, dict):
                raise ValueError("Response must be a JSON object")

            returned_doctor_id = UUID(payload["doctor_id"])

            if returned_doctor_id != doctor_id:
                raise ValueError("MS2 returned a different doctor ID")

            timezone_name = payload["timezone"]

            if not isinstance(timezone_name, str) or not timezone_name:
                raise ValueError("timezone must be a non-empty string")

            ZoneInfo(timezone_name)

            return timezone_name

        except (
            KeyError,
            TypeError,
            ValueError,
            ZoneInfoNotFoundError,
        ) as exc:
            raise DoctorProfileServiceUnavailableError(
                "MS2 returned an invalid doctor profile response"
            ) from exc