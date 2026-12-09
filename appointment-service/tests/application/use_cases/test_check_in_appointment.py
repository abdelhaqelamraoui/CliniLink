
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dto.check_in_appointment_request import (
    CheckInAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.use_cases.check_in_appointment import (
    CheckInAppointmentUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.exceptions.appointment_exceptions import (
    InvalidAppointmentTransitionError,
)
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


def test_check_in_appointment_successfully(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CheckInAppointmentUseCase(unit_of_work)

    checked_in_at = datetime(2027, 3, 15, 9, 55, tzinfo=timezone.utc)

    request = CheckInAppointmentRequest(
        appointment_id=reserved_appointment.id,
        checked_in_at=checked_in_at,
    )

    result = use_case.execute(request)

    assert result.checked_in_at == checked_in_at
    assert result.status == AppointmentStatus.RESERVED
    assert result.version == 2
    assert repository.saved_appointment is result
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_check_in_appointment_not_found():
    repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(repository)
    use_case = CheckInAppointmentUseCase(unit_of_work)

    request = CheckInAppointmentRequest(
        appointment_id=uuid4(),
        checked_in_at=datetime.now(timezone.utc),
    )

    with pytest.raises(AppointmentNotFoundError, match="was not found"):
        use_case.execute(request)

    assert repository.saved_appointment is None
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_check_in_non_reserved_appointment_is_rejected(
    reserved_appointment,
):
    reserved_appointment.transition_to(AppointmentStatus.CANCELLED)

    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CheckInAppointmentUseCase(unit_of_work)

    request = CheckInAppointmentRequest(
        appointment_id=reserved_appointment.id,
        checked_in_at=datetime.now(timezone.utc),
    )

    with pytest.raises(InvalidAppointmentTransitionError):
        use_case.execute(request)

    assert reserved_appointment.status == AppointmentStatus.CANCELLED
    assert reserved_appointment.checked_in_at is None
    assert repository.saved_appointment is None
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_duplicate_check_in_is_rejected(reserved_appointment):
    first_check_in = datetime(2027, 3, 15, 9, 55, tzinfo=timezone.utc)
    reserved_appointment.check_in(first_check_in)

    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CheckInAppointmentUseCase(unit_of_work)

    request = CheckInAppointmentRequest(
        appointment_id=reserved_appointment.id,
        checked_in_at=datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc),
    )

    with pytest.raises(
        InvalidAppointmentTransitionError,
        match="already been checked in",
    ):
        use_case.execute(request)

    assert reserved_appointment.checked_in_at == first_check_in
    assert reserved_appointment.version == 2
    assert repository.saved_appointment is None
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_check_in_rolls_back_when_save_fails(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    repository.should_fail_on_save = True
    unit_of_work = FakeUnitOfWork(repository)

    use_case = CheckInAppointmentUseCase(unit_of_work)

    request = CheckInAppointmentRequest(
        appointment_id=reserved_appointment.id,
        checked_in_at=datetime.now(timezone.utc),
    )

    with pytest.raises(RuntimeError, match="Database save failed"):
        use_case.execute(request)

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True
