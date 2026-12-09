import pytest
from datetime import datetime, timezone
from uuid import uuid4

from app.application.dto.availability_result import AvailabilityResult
from app.application.interfaces.availability_service import AvailabilityService
from app.domain.value_objects.money import Money


def test_availability_service_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        AvailabilityService()


def test_availability_service_implementation_returns_availability_result():
    class FakeAvailabilityService(AvailabilityService):
        def check_availability(
            self,
            doctor_id,
            start_at,
            end_at,
        ):
            return AvailabilityResult(
                is_available=True,
                consultation_price=Money(
                    amount=__import__("decimal").Decimal("50.00"),
                    currency="EUR",
                ),
            )

    service = FakeAvailabilityService()

    result = service.check_availability(
        doctor_id=uuid4(),
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 30, tzinfo=timezone.utc),
    )

    assert isinstance(result, AvailabilityResult)
    assert result.is_available is True
    assert result.consultation_price.amount == 50
    assert result.consultation_price.currency == "EUR"