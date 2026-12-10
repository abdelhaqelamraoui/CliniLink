from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dto.availability_result import AvailabilityResult
from app.application.dto.reschedule_appointment_request import (
    RescheduleAppointmentRequest,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.exceptions.doctor_unavailable_error import (
    DoctorUnavailableError,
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
        self.should_fail_on_save = False

    def get_by_id(self, appointment_id):
        return self.appointments.get(appointment_id)

    def save(self, appointment):
        if self.should_fail_on_save:
            raise RuntimeError("Database save failed")

        self.appointments[appointment.id] = appointment
        self.saved_appointment = appointment


class FakeOutboxRepository:
    def __init__(self):
        self.events = []
        self.should_fail_on_add = False

    def add(self, event):
        if self.should_fail_on_add:
            raise RuntimeError("Outbox save failed")

        self.events.append(event)


class FakeUnitOfWork:
    def __init__(self, appointment_repository):
        self.appointment_repository = appointment_repository
        self.outbox_repository = FakeOutboxRepository()
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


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


def make_available_service():
    return FakeAvailabilityService(
        AvailabilityResult(
            is_available=True,
            consultation_price=Money(Decimal("75.00"), "EUR"),
        )
    )


def make_request(appointment_id):
    new_start_at = datetime(2027, 3, 16, 11, 0, tzinfo=timezone.utc)

    return RescheduleAppointmentRequest(
        appointment_id=appointment_id,
        new_start_at=new_start_at,
        new_end_at=new_start_at + timedelta(minutes=45),
    )


def test_reschedule_appointment_successfully(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)
    availability_service = make_available_service()
    correlation_id = str(uuid4())

    use_case = RescheduleAppointmentUseCase(
        unit_of_work,
        availability_service,
        correlation_id,
    )

    request = make_request(reserved_appointment.id)
    original_price = reserved_appointment.price

    result = use_case.execute(request)

    assert result.start_at == request.new_start_at
    assert result.end_at == request.new_end_at
    assert result.status == AppointmentStatus.RESERVED
    assert result.price == original_price
    assert result.version == 2
    assert repository.saved_appointment is result

    assert availability_service.checked_times == (
        reserved_appointment.doctor_id,
        request.new_start_at,
        request.new_end_at,
    )

    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False

    assert len(unit_of_work.outbox_repository.events) == 1

    event = unit_of_work.outbox_repository.events[0]

    assert event.event_type == "AppointmentRescheduled"
    assert event.event_version == 1
    assert event.aggregate_id == result.id
    assert event.aggregate_version == result.version
    assert event.correlation_id == correlation_id
    assert event.producer == "appointment-service"
    assert event.payload == {
        "patient_id": str(result.patient_id),
        "doctor_id": str(result.doctor_id),
        "previous_appointment_date": "2027-03-15",
        "previous_start_time": "10:00",
        "previous_end_time": "10:30",
        "new_appointment_date": "2027-03-16",
        "new_start_time": "11:00",
        "new_end_time": "11:45",
    }


def test_reschedule_rejects_unavailable_time(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)

    availability_service = FakeAvailabilityService(
        AvailabilityResult(
            is_available=False,
            consultation_price=None,
        )
    )

    use_case = RescheduleAppointmentUseCase(
        unit_of_work,
        availability_service,
    )

    request = make_request(reserved_appointment.id)

    with pytest.raises(DoctorUnavailableError, match="not available"):
        use_case.execute(request)

    assert reserved_appointment.start_at == datetime(
        2027, 3, 15, 10, 0, tzinfo=timezone.utc
    )
    assert reserved_appointment.version == 1
    assert repository.saved_appointment is None
    assert unit_of_work.outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_reschedule_rejects_missing_appointment():
    repository = FakeAppointmentRepository()
    unit_of_work = FakeUnitOfWork(repository)
    availability_service = make_available_service()

    use_case = RescheduleAppointmentUseCase(
        unit_of_work,
        availability_service,
    )

    request = make_request(uuid4())

    with pytest.raises(AppointmentNotFoundError, match="was not found"):
        use_case.execute(request)

    assert availability_service.checked_times is None
    assert unit_of_work.outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_reschedule_rejects_non_reserved_appointment(reserved_appointment):
    reserved_appointment.transition_to(AppointmentStatus.CANCELLED)

    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)
    availability_service = make_available_service()

    use_case = RescheduleAppointmentUseCase(
        unit_of_work,
        availability_service,
    )

    request = make_request(reserved_appointment.id)

    with pytest.raises(AppointmentReschedulingError):
        use_case.execute(request)

    assert repository.saved_appointment is None
    assert unit_of_work.outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_reschedule_rolls_back_when_save_fails(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    repository.should_fail_on_save = True
    unit_of_work = FakeUnitOfWork(repository)

    use_case = RescheduleAppointmentUseCase(
        unit_of_work,
        make_available_service(),
    )

    request = make_request(reserved_appointment.id)

    with pytest.raises(RuntimeError, match="Database save failed"):
        use_case.execute(request)

    assert unit_of_work.outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_reschedule_rolls_back_when_outbox_save_fails(reserved_appointment):
    repository = FakeAppointmentRepository()
    repository.appointments[reserved_appointment.id] = reserved_appointment
    unit_of_work = FakeUnitOfWork(repository)
    unit_of_work.outbox_repository.should_fail_on_add = True

    use_case = RescheduleAppointmentUseCase(
        unit_of_work,
        make_available_service(),
    )

    request = make_request(reserved_appointment.id)

    with pytest.raises(RuntimeError, match="Outbox save failed"):
        use_case.execute(request)

    assert repository.saved_appointment is not None
    assert repository.saved_appointment.start_at == request.new_start_at
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True