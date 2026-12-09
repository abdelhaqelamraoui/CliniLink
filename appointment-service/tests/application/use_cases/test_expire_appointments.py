
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.use_cases.expire_appointments import (
    ExpireAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.repositories.appointment_repository import AppointmentRepository
from app.domain.value_objects.money import Money


class FakeAppointmentRepository(AppointmentRepository):
    def __init__(self, candidates=None):
        self.candidates = candidates or []
        self.saved_appointments = []
        self.requested_time = None
        self.should_fail_on_save = False

    def get_by_id(self, appointment_id):
        return None

    def save(self, appointment):
        if self.should_fail_on_save:
            raise RuntimeError("Database save failed")

        self.saved_appointments.append(appointment)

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
        self.requested_time = now
        return self.candidates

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


def create_reserved_appointment(start_at):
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


def test_expire_appointments_successfully():
    now = datetime(2027, 3, 15, 10, 7, tzinfo=timezone.utc)

    overdue_appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    )

    repository = FakeAppointmentRepository(
        candidates=[overdue_appointment]
    )
    unit_of_work = FakeUnitOfWork(repository)

    use_case = ExpireAppointmentsUseCase(unit_of_work)

    result = use_case.execute(now)

    assert result == 1
    assert overdue_appointment.status == AppointmentStatus.EXPIRED
    assert overdue_appointment.version == 2
    assert repository.saved_appointments == [overdue_appointment]
    assert repository.requested_time == now
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_expire_appointments_does_not_save_appointments_below_threshold():
    now = datetime(2027, 3, 15, 10, 5, tzinfo=timezone.utc)

    appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    )

    repository = FakeAppointmentRepository(candidates=[appointment])
    unit_of_work = FakeUnitOfWork(repository)
    use_case = ExpireAppointmentsUseCase(unit_of_work)

    result = use_case.execute(now)

    assert result == 0
    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.version == 1
    assert repository.saved_appointments == []
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_expire_appointments_skips_checked_in_appointments():
    now = datetime(2027, 3, 15, 10, 20, tzinfo=timezone.utc)

    appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    )
    appointment.checked_in_at = datetime(
        2027, 3, 15, 10, 5, tzinfo=timezone.utc
    )

    repository = FakeAppointmentRepository(candidates=[appointment])
    unit_of_work = FakeUnitOfWork(repository)
    use_case = ExpireAppointmentsUseCase(unit_of_work)

    result = use_case.execute(now)

    assert result == 0
    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.version == 1
    assert repository.saved_appointments == []
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_expire_appointments_returns_zero_when_no_candidates_exist():
    now = datetime(2027, 3, 15, 10, 20, tzinfo=timezone.utc)

    repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(repository)
    use_case = ExpireAppointmentsUseCase(unit_of_work)

    result = use_case.execute(now)

    assert result == 0
    assert repository.saved_appointments == []
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_expire_appointments_processes_multiple_candidates():
    now = datetime(2027, 3, 15, 10, 20, tzinfo=timezone.utc)

    first_appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    )

    second_appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    )
    second_appointment.checked_in_at = datetime(
        2027, 3, 15, 10, 5, tzinfo=timezone.utc
    )

    third_appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 15, tzinfo=timezone.utc)
    )

    repository = FakeAppointmentRepository(
        candidates=[
            first_appointment,
            second_appointment,
            third_appointment,
        ]
    )
    unit_of_work = FakeUnitOfWork(repository)

    use_case = ExpireAppointmentsUseCase(unit_of_work)

    result = use_case.execute(now)

    assert result == 1
    assert first_appointment.status == AppointmentStatus.EXPIRED
    assert second_appointment.status == AppointmentStatus.RESERVED
    assert third_appointment.status == AppointmentStatus.RESERVED
    assert repository.saved_appointments == [first_appointment]
    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_expire_appointments_rolls_back_when_save_fails():
    now = datetime(2027, 3, 15, 10, 20, tzinfo=timezone.utc)

    first_appointment = create_reserved_appointment(
        datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)
    )

    repository = FakeAppointmentRepository(
        candidates=[first_appointment]
    )
    repository.should_fail_on_save = True

    unit_of_work = FakeUnitOfWork(repository)
    use_case = ExpireAppointmentsUseCase(unit_of_work)

    with pytest.raises(RuntimeError, match="Database save failed"):
        use_case.execute(now)

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True
