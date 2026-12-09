from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.application.dto.batch_cancel_appointments_request import (
    BatchCancelAppointmentsRequest,
)
from app.application.dto.batch_cancel_appointments_result import (
    BatchCancelAppointmentsResult,
    UnchangedAppointment,
)
from app.domain.enums.appointment_status import AppointmentStatus
from app.infrastructure.persistence.availability_change_operation_model import (
    AvailabilityChangeOperationModel,
)
from app.infrastructure.persistence.availability_change_operation_repository_impl import (
    SqlAlchemyAvailabilityChangeOperationRepository,
)
from app.infrastructure.persistence.base import Base


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)

    session_factory = sessionmaker(bind=engine)
    db_session = session_factory()

    try:
        yield db_session
    finally:
        db_session.close()
        engine.dispose()


@pytest.fixture
def repository(session):
    return SqlAlchemyAvailabilityChangeOperationRepository(session)


def make_request() -> BatchCancelAppointmentsRequest:
    return BatchCancelAppointmentsRequest(
        operation_id=uuid4(),
        doctor_id=uuid4(),
        appointment_ids=(uuid4(), uuid4()),
        cancellation_reason="Doctor availability changed",
    )


def test_register_operation_persists_original_request(repository, session):
    request = make_request()

    repository.register_operation(request)

    model = session.get(
        AvailabilityChangeOperationModel,
        request.operation_id,
    )

    assert model is not None
    assert model.doctor_id == request.doctor_id
    assert model.appointment_ids == [
        str(appointment_id)
        for appointment_id in request.appointment_ids
    ]
    assert model.cancellation_reason == request.cancellation_reason


def test_matches_request_returns_true_for_same_request(repository):
    request = make_request()
    repository.register_operation(request)

    assert repository.matches_request(request) is True


def test_matches_request_returns_false_for_different_doctor(repository):
    request = make_request()
    repository.register_operation(request)

    different_request = BatchCancelAppointmentsRequest(
        operation_id=request.operation_id,
        doctor_id=uuid4(),
        appointment_ids=request.appointment_ids,
        cancellation_reason=request.cancellation_reason,
    )

    assert repository.matches_request(different_request) is False


def test_matches_request_returns_false_for_different_appointment_ids(
    repository,
):
    request = make_request()
    repository.register_operation(request)

    different_request = BatchCancelAppointmentsRequest(
        operation_id=request.operation_id,
        doctor_id=request.doctor_id,
        appointment_ids=(uuid4(),),
        cancellation_reason=request.cancellation_reason,
    )

    assert repository.matches_request(different_request) is False


def test_matches_request_returns_false_for_different_reason(repository):
    request = make_request()
    repository.register_operation(request)

    different_request = BatchCancelAppointmentsRequest(
        operation_id=request.operation_id,
        doctor_id=request.doctor_id,
        appointment_ids=request.appointment_ids,
        cancellation_reason="Another reason",
    )

    assert repository.matches_request(different_request) is False


def test_matches_request_returns_false_for_unknown_operation(repository):
    request = make_request()

    assert repository.matches_request(request) is False


def test_save_and_retrieve_completed_result(repository, session):
    request = make_request()
    repository.register_operation(request)

    cancelled_id = request.appointment_ids[0]
    unchanged_id = request.appointment_ids[1]

    result = BatchCancelAppointmentsResult(
        operation_id=request.operation_id,
        cancelled_appointment_ids=(cancelled_id,),
        unchanged_appointments=(
            UnchangedAppointment(
                appointment_id=unchanged_id,
                current_status=AppointmentStatus.COMPLETED,
            ),
        ),
    )

    repository.save_result(result)

    retrieved = repository.get_by_operation_id(request.operation_id)

    assert retrieved == result


def test_get_by_operation_id_returns_none_for_unknown_operation(repository):
    assert repository.get_by_operation_id(uuid4()) is None


def test_get_by_operation_id_returns_none_for_incomplete_operation(
    repository,
):
    request = make_request()
    repository.register_operation(request)

    assert repository.get_by_operation_id(request.operation_id) is None


def test_save_result_rejects_unregistered_operation(repository):
    result = BatchCancelAppointmentsResult(
        operation_id=uuid4(),
        cancelled_appointment_ids=(uuid4(),),
        unchanged_appointments=(),
    )

    with pytest.raises(ValueError, match="has not been registered"):
        repository.save_result(result)