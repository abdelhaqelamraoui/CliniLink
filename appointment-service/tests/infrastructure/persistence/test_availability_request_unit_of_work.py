from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.application.dto.affected_period import AffectedPeriod
from app.application.dto.availability_change_request import (
    AvailabilityChangeRequest,
)
from app.application.dto.availability_change_result import (
    AvailabilityChangeResult,
)
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (
    SqlAlchemyUnitOfWork,
)


def test_unit_of_work_exposes_availability_request_repository():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(bind=engine)
    session = testing_session()

    try:
        unit_of_work = SqlAlchemyUnitOfWork(session)

        assert unit_of_work.availability_request_repository.session is session
    finally:
        session.close()
        engine.dispose()


def test_availability_request_and_result_are_persisted_in_same_transaction():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(bind=engine)
    session = testing_session()

    try:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        operation_id = uuid4()
        doctor_id = uuid4()
        appointment_id = uuid4()

        request = AvailabilityChangeRequest(
            operation_id=operation_id,
            doctor_id=doctor_id,
            affected_periods=(
                AffectedPeriod(
                    start_at=datetime(
                        2027, 3, 15, 10, 0, tzinfo=timezone.utc
                    ),
                    end_at=datetime(
                        2027, 3, 15, 11, 0, tzinfo=timezone.utc
                    ),
                ),
            ),
        )

        result = AvailabilityChangeResult(
            operation_id=operation_id,
            success=True,
            cancelled_appointment_ids=(appointment_id,),
        )

        repository = unit_of_work.availability_request_repository
        repository.register(request)

        assert repository.operation_exists(operation_id)
        assert repository.matches(request)

        repository.save_result(result)
        unit_of_work.commit()
        session.expire_all()

        stored_result = repository.get_result(operation_id)

        assert stored_result == result
    finally:
        session.close()
        engine.dispose()


def test_availability_request_repository_rolls_back_registration():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(bind=engine)
    session = testing_session()

    try:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        operation_id = uuid4()

        request = AvailabilityChangeRequest(
            operation_id=operation_id,
            doctor_id=uuid4(),
            affected_periods=(
                AffectedPeriod(
                    start_at=datetime(
                        2027, 3, 15, 10, 0, tzinfo=timezone.utc
                    ),
                    end_at=datetime(
                        2027, 3, 15, 11, 0, tzinfo=timezone.utc
                    ),
                ),
            ),
        )

        repository = unit_of_work.availability_request_repository
        repository.register(request)
        unit_of_work.rollback()

        assert not repository.operation_exists(operation_id)
    finally:
        session.close()
        engine.dispose()