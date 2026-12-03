from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dto.availability_result import AvailabilityResult
from app.application.dto.reschedule_appointment_request import (
    RescheduleAppointmentRequest,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    AppointmentReschedulingError,
)
from app.domain.value_objects.money import Money


class FakeAppointmentRepository:
    def __init__(self):
        self.appointments = {}
        self.saved_appointment = None

    def get_by_id(self, appointment_id):
        return self.appointments.get(appointment_id)

    def save(self, appointment):
        self.appointments[appointment.id] = appointment
        self.saved_appointment = appointment


class FakeAvailabilityService:
    def __init__(self, result):
        self.result = result
        self.checked_times = None

    def check_availability(self, doctor_id, start_at, end_at):
        self.checked_times = (doctor_id, start_at, end_at)
        return self.result


@pytest.fixture
def reserved_appointment():
    start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=start_at,
        end_at=start_at + timedelta(minutes=30),
        price=Money(Decimal("50.00"), "EUR"),
    )

    appointment.transition_to(AppointmentStatus.RESERVED)

    return appointment


def test_reschedule_appointment_successfully(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=True,
            consultation_price=Money(Decimal("75.00"), "EUR"),
        )
    )

    use_case = RescheduleAppointmentUseCase(
        repository,
        availability_service,
    )

    new_start_at = datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc)
    new_end_at = new_start_at + timedelta(minutes=45)
    original_price = reserved_appointment.price

    request = RescheduleAppointmentRequest(
        appointment_id=reserved_appointment.id,
        new_start_at=new_start_at,
        new_end_at=new_end_at,
    )

    result = use_case.execute(request)

    assert result.start_at == new_start_at
    assert result.end_at == new_end_at
    assert result.status == AppointmentStatus.RESERVED
    assert result.price == original_price
    assert result.version == 2
    assert repository.saved_appointment is result

    assert availability_service.checked_times == (
        reserved_appointment.doctor_id,
        new_start_at,
        new_end_at,
    )


def test_reschedule_rejects_unavailable_time(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=False,
            consultation_price=None,
        )
    )

    use_case = RescheduleAppointmentUseCase(
        repository,
        availability_service,
    )

    new_start_at = datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc)
    new_end_at = new_start_at + timedelta(minutes=30)

    request = RescheduleAppointmentRequest(
        appointment_id=reserved_appointment.id,
        new_start_at=new_start_at,
        new_end_at=new_end_at,
    )

    with pytest.raises(ValueError, match="not available"):
        use_case.execute(request)

    assert reserved_appointment.start_at == datetime(
        2027, 3, 15, 10, 0, tzinfo=timezone.utc
    )
    assert reserved_appointment.version == 1
    assert repository.saved_appointment is None


def test_reschedule_rejects_missing_appointment():
    repository = FakeAppointmentRepository()

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=True,
            consultation_price=Money(Decimal("50.00"), "EUR"),
        )
    )

    use_case = RescheduleAppointmentUseCase(
        repository,
        availability_service,
    )

    request = RescheduleAppointmentRequest(
        appointment_id=uuid4(),
        new_start_at=datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc),
        new_end_at=datetime(2027, 3, 16, 11, 30, tzinfo=timezone.utc),
    )

    with pytest.raises(ValueError, match="was not found"):
        use_case.execute(request)

    assert availability_service.checked_times is None


def test_reschedule_rejects_non_reserved_appointment(reserved_appointment):
    reserved_appointment.transition_to(AppointmentStatus.CANCELLED)

    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=True,
            consultation_price=Money(Decimal("50.00"), "EUR"),
        )
    )

    use_case = RescheduleAppointmentUseCase(
        repository,
        availability_service,
    )

    new_start_at = datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc)
    new_end_at = new_start_at + timedelta(minutes=30)

    request = RescheduleAppointmentRequest(
        appointment_id=reserved_appointment.id,
        new_start_at=new_start_at,
        new_end_at=new_end_at,
    )

    with pytest.raises(AppointmentReschedulingError):
        use_case.execute(request)

    assert availability_service.checked_times == (
        reserved_appointment.doctor_id,
        new_start_at,
        new_end_at,
    )
    assert repository.saved_appointment is None
    