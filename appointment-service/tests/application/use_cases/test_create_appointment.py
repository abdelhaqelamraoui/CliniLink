
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.application.dto.availability_result import AvailabilityResult
from app.application.dto.create_appointment_request import (
    CreateAppointmentRequest,
)
from app.application.interfaces.availability_service import AvailabilityService
from app.application.use_cases.create_appointment import CreateAppointmentUseCase
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.repositories.appointment_repository import AppointmentRepository
from app.domain.value_objects.money import Money


class FakeAppointmentRepository(AppointmentRepository):
    def __init__(self):
        self.saved_appointment = None

    def get_by_id(self, appointment_id):
        return None

    def save(self, appointment):
        self.saved_appointment = appointment

    def find_by_patient_id(self, patient_id):
        return []

    def find_by_doctor_and_date(self, doctor_id, appointment_date):
        return []

    def find_expiration_candidates(self, now):
        return []

    def find_reserved_overlapping_period(
        self,
        doctor_id,
        start_at,
        end_at,
    ):
        return []


class FakeAvailabilityService(AvailabilityService):
    def __init__(self, result):
        self.result = result

    def check_availability(self, doctor_id, start_at, end_at):
        return self.result


def create_request():
    return CreateAppointmentRequest(
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2027, 3, 1, 10, 30, tzinfo=timezone.utc),
    )


def test_create_appointment_successfully():
    repository = FakeAppointmentRepository()

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=True,
            consultation_price=Money(
                amount=Decimal("50.00"),
                currency="EUR",
            ),
        )
    )

    use_case = CreateAppointmentUseCase(
        appointment_repository=repository,
        availability_service=availability_service,
    )

    request = create_request()
    result = use_case.execute(request)

    assert isinstance(result, Appointment)
    assert result.patient_id == request.patient_id
    assert result.doctor_id == request.doctor_id
    assert result.facility_id == request.facility_id
    assert result.start_at == request.start_at
    assert result.end_at == request.end_at
    assert result.price == Money(Decimal("50.00"), "EUR")
    assert result.status == AppointmentStatus.RESERVED

    assert repository.saved_appointment is result


def test_create_appointment_is_rejected_when_doctor_is_unavailable():
    repository = FakeAppointmentRepository()

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=False,
            consultation_price=None,
        )
    )

    use_case = CreateAppointmentUseCase(
        appointment_repository=repository,
        availability_service=availability_service,
    )

    request = create_request()
    result = use_case.execute(request)

    assert isinstance(result, Appointment)
    assert result.status == AppointmentStatus.REJECTED
    assert result.price is None

    assert repository.saved_appointment is result
