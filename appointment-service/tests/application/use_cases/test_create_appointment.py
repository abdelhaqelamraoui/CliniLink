
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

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
        self.should_fail_on_save = False

    def get_by_id(self, appointment_id):
        return None

    def save(self, appointment):
        if self.should_fail_on_save:
            raise RuntimeError("Database save failed")

        self.saved_appointment = appointment

    def find_by_patient_id(self, patient_id):
        return []

    def find_by_doctor_and_date(
        self,
        doctor_id,
        appointment_date,
        timezone_name,
    ):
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


class FakeUnitOfWork:
    def __init__(self, appointment_repository):
        self.appointment_repository = appointment_repository
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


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
    unit_of_work = FakeUnitOfWork(repository)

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
        unit_of_work=unit_of_work,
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
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_create_appointment_is_rejected_when_doctor_is_unavailable():
    repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(repository)

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=False,
            consultation_price=None,
        )
    )

    use_case = CreateAppointmentUseCase(
        unit_of_work=unit_of_work,
        availability_service=availability_service,
    )

    request = create_request()
    result = use_case.execute(request)

    assert isinstance(result, Appointment)
    assert result.status == AppointmentStatus.REJECTED
    assert result.price is None

    assert repository.saved_appointment is result
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_create_appointment_rolls_back_when_save_fails():
    repository = FakeAppointmentRepository()
    repository.should_fail_on_save = True

    unit_of_work = FakeUnitOfWork(repository)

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
        unit_of_work=unit_of_work,
        availability_service=availability_service,
    )

    with pytest.raises(RuntimeError, match="Database save failed"):
        use_case.execute(create_request())

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True
