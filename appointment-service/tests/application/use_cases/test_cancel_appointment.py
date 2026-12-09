
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dto.cancel_appointment_request import (
    CancelAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.use_cases.cancel_appointment import (
    CancelAppointmentUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money


class FakeAppointmentRepository:
    def __init__(self):
        self.appointments = {}
        self.saved_appointment = None
        self.should_fail_on_save = False

    def get_by_id(self, appointment_id):
        return self.appointments.get(appointment_id)

    def save(self, appointment):
        if self.should_fail_on_save:
            raise RuntimeError("Database save failed")

        self.appointments[appointment.id] = appointment
        self.saved_appointment = appointment


class FakeUnitOfWork:
    def __init__(self, appointment_repository):
        self.appointment_repository = appointment_repository
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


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


def test_cancel_appointment_successfully(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CancelAppointmentUseCase(unit_of_work)

    request = CancelAppointmentRequest(
        appointment_id=reserved_appointment.id,
        cancellation_reason="Patient request",
        cancelled_by=reserved_appointment.patient_id,
    )

    result = use_case.execute(request)

    assert result.status == AppointmentStatus.CANCELLED
    assert result.cancellation_reason == "Patient request"
    assert result.cancelled_by == reserved_appointment.patient_id
    assert result.version == 2
    assert repository.saved_appointment is result
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_cancel_appointment_not_found():
    repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(repository)
    use_case = CancelAppointmentUseCase(unit_of_work)

    request = CancelAppointmentRequest(
        appointment_id=uuid4(),
        cancellation_reason="Patient request",
        cancelled_by=uuid4(),
    )

    with pytest.raises(AppointmentNotFoundError, match="was not found"):
        use_case.execute(request)

    assert repository.saved_appointment is None
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is False


def test_cancel_appointment_rejects_invalid_domain_cancellation(
    reserved_appointment,
):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CancelAppointmentUseCase(unit_of_work)

    request = CancelAppointmentRequest(
        appointment_id=reserved_appointment.id,
        cancellation_reason="   ",
        cancelled_by=reserved_appointment.patient_id,
    )

    with pytest.raises(Exception):
        use_case.execute(request)

    assert reserved_appointment.status == AppointmentStatus.RESERVED
    assert repository.saved_appointment is None
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_cancel_appointment_rolls_back_when_save_fails(
    reserved_appointment,
):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    repository.should_fail_on_save = True
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CancelAppointmentUseCase(unit_of_work)

    request = CancelAppointmentRequest(
        appointment_id=reserved_appointment.id,
        cancellation_reason="Patient request",
        cancelled_by=reserved_appointment.patient_id,
    )

    with pytest.raises(RuntimeError, match="Database save failed"):
        use_case.execute(request)

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True
