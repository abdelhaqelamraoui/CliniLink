
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.dto.batch_cancel_appointments_result import (
    BatchCancelAppointmentsResult,
    UnchangedAppointment,
)
from app.application.exceptions.appointment_exceptions import (
    AppointmentNotFoundError,
)
from app.application.use_cases.batch_cancel_appointments import (
    BatchCancelAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money


class FakeAppointmentRepository:
    def __init__(self):
        self.appointments = {}
        self.saved_appointments = []
        self.should_fail_on_save = False

    def get_by_id(self, appointment_id):
        return self.appointments.get(appointment_id)

    def save(self, appointment):
        if self.should_fail_on_save:
            raise RuntimeError("Database save failed")

        self.appointments[appointment.id] = appointment
        self.saved_appointments.append(appointment)


class FakeOperationRepository:
    def __init__(self):
        self.requests = {}
        self.results = {}
        self.should_fail_on_save_result = False

    def operation_exists(self, operation_id):
        return operation_id in self.requests

    def get_by_operation_id(self, operation_id):
        return self.results.get(operation_id)

    def register_operation(self, request):
        if request.operation_id in self.requests:
            raise ValueError("Operation already registered")

        self.requests[request.operation_id] = request

    def matches_request(self, request):
        stored = self.requests.get(request.operation_id)
        return stored == request

    def save_result(self, result):
        if self.should_fail_on_save_result:
            raise RuntimeError("Operation result save failed")

        self.results[result.operation_id] = result


class FakeOutboxRepository:
    def __init__(self):
        self.events = []
        self.should_fail_on_add = False

    def add(self, event):
        if self.should_fail_on_add:
            raise RuntimeError("Outbox save failed")

        self.events.append(event)


class FakeUnitOfWork:
    def __init__(
        self,
        appointment_repository,
        operation_repository,
        outbox_repository,
    ):
        self.appointment_repository = appointment_repository
        self.availability_change_operation_repository = operation_repository
        self.outbox_repository = outbox_repository
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


@pytest.fixture
def doctor_id():
    return uuid4()


@pytest.fixture
def reserved_appointments(doctor_id):
    appointments = []

    for _ in range(2):
        start_at = datetime(2027, 3, 15, 10, 0, tzinfo=timezone.utc)

        appointment = Appointment(
            id=uuid4(),
            patient_id=uuid4(),
            doctor_id=doctor_id,
            facility_id=uuid4(),
            start_at=start_at,
            end_at=start_at + timedelta(minutes=30),
            price=Money(Decimal("50.00"), "EUR"),
        )

        appointment.transition_to(AppointmentStatus.RESERVED)
        appointments.append(appointment)

    return appointments


def make_request(doctor_id, appointment_ids):
    return BatchCancelAppointmentsRequest(
        operation_id=uuid4(),
        doctor_id=doctor_id,
        appointment_ids=tuple(appointment_ids),
        cancellation_reason="Doctor availability changed",
    )


def build_use_case(appointments, correlation_id=None):
    appointment_repository = FakeAppointmentRepository()
    appointment_repository.appointments = {
        appointment.id: appointment
        for appointment in appointments
    }

    operation_repository = FakeOperationRepository()
    outbox_repository = FakeOutboxRepository()

    unit_of_work = FakeUnitOfWork(
        appointment_repository,
        operation_repository,
        outbox_repository,
    )

    return (
        BatchCancelAppointmentsUseCase(
            unit_of_work,
            correlation_id=correlation_id,
        ),
        appointment_repository,
        operation_repository,
        outbox_repository,
        unit_of_work,
    )


def test_batch_cancel_cancels_all_reserved_appointments(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        appointment_repository,
        _,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    request = make_request(
        doctor_id,
        [appointment.id for appointment in reserved_appointments],
    )

    result = use_case.execute(request)

    assert result.operation_id == request.operation_id
    assert result.cancelled_appointment_ids == tuple(
        appointment.id for appointment in reserved_appointments
    )
    assert result.unchanged_appointments == ()

    for appointment in reserved_appointments:
        assert appointment.status == AppointmentStatus.CANCELLED
        assert appointment.cancellation_reason == request.cancellation_reason
        assert appointment.cancelled_by is None
        assert appointment.version == 2

    assert len(appointment_repository.saved_appointments) == 2
    assert len(outbox_repository.events) == 2

    for appointment, event in zip(
        reserved_appointments,
        outbox_repository.events,
    ):
        assert event.event_type == "AppointmentCancelled"
        assert event.event_version == 1
        assert event.aggregate_id == appointment.id
        assert event.aggregate_version == appointment.version
        assert event.producer == "appointment-service"
        assert event.payload == {
            "patient_id": str(appointment.patient_id),
            "doctor_id": str(appointment.doctor_id),
            "appointment_date": "2027-03-15",
            "start_time": "10:00",
            "end_time": "10:30",
            "cancellation_reason": request.cancellation_reason,
            "cancelled_by": None,
        }

    assert unit_of_work.committed is True
    assert unit_of_work.rolled_back is False


def test_batch_cancel_uses_provided_correlation_id(
    doctor_id,
    reserved_appointments,
):
    correlation_id = str(uuid4())

    use_case, _, _, outbox_repository, _ = build_use_case(
        reserved_appointments,
        correlation_id=correlation_id,
    )

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    use_case.execute(request)

    assert len(outbox_repository.events) == 1
    assert outbox_repository.events[0].correlation_id == correlation_id


def test_batch_cancel_reports_non_reserved_appointments_as_unchanged(
    doctor_id,
    reserved_appointments,
):
    appointment = reserved_appointments[0]
    appointment.complete()

    use_case, _, _, outbox_repository, unit_of_work = build_use_case(
        [appointment]
    )
    request = make_request(doctor_id, [appointment.id])

    result = use_case.execute(request)

    assert result.cancelled_appointment_ids == ()
    assert result.unchanged_appointments == (
        UnchangedAppointment(
            appointment_id=appointment.id,
            current_status=AppointmentStatus.COMPLETED,
        ),
    )
    assert appointment.status == AppointmentStatus.COMPLETED
    assert outbox_repository.events == []
    assert unit_of_work.committed is True


def test_batch_cancel_rejects_missing_appointment(
    doctor_id,
    reserved_appointments,
):
    use_case, _, _, _, unit_of_work = build_use_case(
        [reserved_appointments[0]]
    )
    request = make_request(
        doctor_id,
        [reserved_appointments[0].id, uuid4()],
    )

    with pytest.raises(AppointmentNotFoundError, match="was not found"):
        use_case.execute(request)

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_rejects_appointment_owned_by_another_doctor(
    reserved_appointments,
):
    appointment = reserved_appointments[0]
    use_case, _, _, _, unit_of_work = build_use_case([appointment])

    request = make_request(uuid4(), [appointment.id])

    with pytest.raises(ValueError, match="does not belong"):
        use_case.execute(request)

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_returns_stored_result_for_same_request(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        _,
        operation_repository,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    request = make_request(
        doctor_id,
        [appointment.id for appointment in reserved_appointments],
    )

    original_result = BatchCancelAppointmentsResult(
        operation_id=request.operation_id,
        cancelled_appointment_ids=(reserved_appointments[0].id,),
        unchanged_appointments=(),
    )

    operation_repository.requests[request.operation_id] = request
    operation_repository.results[request.operation_id] = original_result

    result = use_case.execute(request)

    assert result is original_result
    assert outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_rejects_reuse_of_operation_id_for_different_request(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        _,
        operation_repository,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    original_result = BatchCancelAppointmentsResult(
        operation_id=request.operation_id,
        cancelled_appointment_ids=(reserved_appointments[0].id,),
        unchanged_appointments=(),
    )

    operation_repository.requests[request.operation_id] = request
    operation_repository.results[request.operation_id] = original_result

    different_request = BatchCancelAppointmentsRequest(
        operation_id=request.operation_id,
        doctor_id=doctor_id,
        appointment_ids=(reserved_appointments[1].id,),
        cancellation_reason=request.cancellation_reason,
    )

    with pytest.raises(ValueError, match="different request"):
        use_case.execute(different_request)

    assert outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_rolls_back_when_appointment_save_fails(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        appointment_repository,
        _,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    appointment_repository.should_fail_on_save = True

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    with pytest.raises(RuntimeError, match="Database save failed"):
        use_case.execute(request)

    assert outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_rolls_back_when_outbox_save_fails(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        _,
        _,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    outbox_repository.should_fail_on_add = True

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    with pytest.raises(RuntimeError, match="Outbox save failed"):
        use_case.execute(request)

    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_rolls_back_when_result_save_fails(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        _,
        operation_repository,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    operation_repository.should_fail_on_save_result = True

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    with pytest.raises(RuntimeError, match="Operation result save failed"):
        use_case.execute(request)

    assert len(outbox_repository.events) == 1
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True


def test_batch_cancel_registers_operation_and_saves_result(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        _,
        operation_repository,
        _,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    result = use_case.execute(request)

    assert operation_repository.requests[request.operation_id] == request
    assert operation_repository.results[request.operation_id] == result
    assert unit_of_work.committed is True


def test_batch_cancel_rejects_existing_incomplete_operation(
    doctor_id,
    reserved_appointments,
):
    (
        use_case,
        appointment_repository,
        operation_repository,
        outbox_repository,
        unit_of_work,
    ) = build_use_case(reserved_appointments)

    request = make_request(
        doctor_id,
        [reserved_appointments[0].id],
    )

    operation_repository.requests[request.operation_id] = request

    with pytest.raises(RuntimeError, match="no completed result"):
        use_case.execute(request)

    assert reserved_appointments[0].status == AppointmentStatus.RESERVED
    assert appointment_repository.saved_appointments == []
    assert outbox_repository.events == []
    assert unit_of_work.committed is False
    assert unit_of_work.rolled_back is True
