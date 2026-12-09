from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.use_cases.batch_cancel_appointments import (
    BatchCancelAppointmentsUseCase,
)
from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.appointment_model import AppointmentModel
from app.infrastructure.persistence.availability_change_operation_model import (
    AvailabilityChangeOperationModel,
)
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
)

@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")

    # Both models must be imported before creating the schema.
    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = testing_session()

    yield session

    session.close()
    engine.dispose()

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

def seed_appointment(db_session, appointment):
    unit_of_work = SqlAlchemyUnitOfWork(db_session)
    unit_of_work.appointment_repository.save(appointment)
    unit_of_work.commit()

def make_request(appointment):
    return BatchCancelAppointmentsRequest(
        operation_id=uuid4(),
        doctor_id=appointment.doctor_id,
        appointment_ids=(appointment.id,),
        cancellation_reason="Doctor availability changed",
    )

def test_batch_cancellation_commits_both_repositories(
    db_session,
    reserved_appointment,
):
    seed_appointment(db_session, reserved_appointment)

    unit_of_work = SqlAlchemyUnitOfWork(db_session)
    use_case = BatchCancelAppointmentsUseCase(unit_of_work)
    request = make_request(reserved_appointment)

    result = use_case.execute(request)

    assert result.cancelled_appointment_ids == (
        reserved_appointment.id,
    )

    stored_appointment = db_session.get(
        AppointmentModel,
        reserved_appointment.id,
    )
    stored_operation = db_session.get(
        AvailabilityChangeOperationModel,
        request.operation_id,
    )

    assert stored_appointment.status == AppointmentStatus.CANCELLED.value
    assert stored_appointment.cancellation_reason == (
        request.cancellation_reason
    )

    assert stored_operation is not None
    assert stored_operation.cancelled_appointment_ids == [
        str(reserved_appointment.id)
    ]
    assert stored_operation.unchanged_appointments == []

    assert (
        unit_of_work.availability_change_operation_repository
        .get_by_operation_id(request.operation_id)
        == result
    )

def test_batch_cancellation_rolls_back_both_repositories_when_result_save_fails(
    db_session,
    reserved_appointment,
    monkeypatch,
):
    seed_appointment(db_session, reserved_appointment)

    unit_of_work = SqlAlchemyUnitOfWork(db_session)
    use_case = BatchCancelAppointmentsUseCase(unit_of_work)
    request = make_request(reserved_appointment)

    def fail_saving_result(result):
        raise RuntimeError("Simulated operation result failure")

    monkeypatch.setattr(
        unit_of_work.availability_change_operation_repository,
        "save_result",
        fail_saving_result,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated operation result failure",
    ):
        use_case.execute(request)

    stored_appointment = db_session.get(
        AppointmentModel,
        reserved_appointment.id,
    )

    stored_operation = db_session.get(
        AvailabilityChangeOperationModel,
        request.operation_id,
    )

    assert stored_appointment.status == AppointmentStatus.RESERVED.value
    assert stored_appointment.cancellation_reason is None
    assert stored_operation is None