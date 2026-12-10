
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

import httpx

from app.application.dto.availability_result import AvailabilityResult
from app.application.exceptions.availability_service_unavailable_error import (
    AvailabilityServiceUnavailableError,
)
from app.application.interfaces.availability_service import (
    AvailabilityService,
)
from app.domain.value_objects.money import Money
from app.infrastructure.observability.correlation_context import (
    correlation_id_context,
)


class MS2AvailabilityClient(AvailabilityService):
    """HTTP client for the Doctor and Availability Service (MS2)."""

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

    def check_availability(
        self,
        doctor_id: UUID,
        start_at: datetime,
        end_at: datetime,
    ) -> AvailabilityResult:
        """Check availability and retrieve the consultation price from MS2."""

        if (
            start_at.tzinfo is None
            or start_at.utcoffset() is None
            or end_at.tzinfo is None
            or end_at.utcoffset() is None
        ):
            raise ValueError("Appointment datetimes must be timezone-aware")

        if (
            not self.internal_token
            or len(self.internal_token) < 32
        ):
            raise AvailabilityServiceUnavailableError(
                "MS3-to-MS2 internal authentication is not configured"
            )

        endpoint = (
            f"{self.base_url}/internal/v1/doctors/"
            f"{doctor_id}/slots/check"
        )

        params = {
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
        }

        correlation_id = correlation_id_context.get() or str(uuid4())

        headers = {
            "Authorization": f"Bearer {self.internal_token}",
            "X-Correlation-ID": correlation_id,
        }

        try:
            response = httpx.get(
                endpoint,
                params=params,
                headers=headers,
                timeout=self.timeout,
            )
            response.raise_for_status()

        except httpx.HTTPError as exc:
            raise AvailabilityServiceUnavailableError(
                "MS2 availability verification failed"
            ) from exc

        try:
            payload = response.json()

            if not isinstance(payload, dict):
                raise ValueError("Response must be a JSON object")

            is_available = payload["is_available"]
            consultation_price = payload["consultation_price"]

            if not isinstance(is_available, bool):
                raise ValueError("is_available must be a boolean")

            if not is_available:
                if consultation_price is not None:
                    raise ValueError(
                        "Unavailable slots must not include a price"
                    )

                return AvailabilityResult(
                    is_available=False,
                    consultation_price=None,
                )

            if not isinstance(consultation_price, dict):
                raise ValueError(
                    "Available slots must include a consultation price"
                )

            amount = Decimal(consultation_price["amount"])
            currency = consultation_price["currency"]

            money = Money(
                amount=amount,
                currency=currency,
            )

            return AvailabilityResult(
                is_available=True,
                consultation_price=money,
            )

        except (
            KeyError,
            TypeError,
            ValueError,
            InvalidOperation,
        ) as exc:
            raise AvailabilityServiceUnavailableError(
                "MS2 returned an invalid availability response"
            ) from exc
