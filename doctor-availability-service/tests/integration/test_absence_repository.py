from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.domain.entities.absence import Absence
from app.domain.events.doctor_absence_recorded import DoctorAbsenceRecorded
from app.infrastructure.persistence.absence_repository import (
    SqlAlchemyAbsenceRepository,
)
from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.models import (
    AbsenceModel,
    DoctorModel,
    OutboxEventModel,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db_session:
        doctor = DoctorModel(
            id=uuid4(),
            user_id=uuid4(),
            facility_id=uuid4(),
            name="Test Doctor",
            specialty="General Medicine",
            consultation_price=50.00,
            currency="EUR",
            average_rating=0.0,
            rating_count=0,
        )
        db_session.add(doctor)
        db_session.commit()

        yield db_session, doctor.id

    Base.metadata.drop_all(engine)
    engine.dispose()


def make_absence() -> Absence:
    return Absence(
        id=uuid4(),
        start_date=datetime(2026, 12, 10, 9, 0, tzinfo=UTC),
        end_date=datetime(2026, 12, 10, 17, 0, tzinfo=UTC),
        reason="Annual leave",
    )


def make_event(doctor_id, absence) -> DoctorAbsenceRecorded:
    return DoctorAbsenceRecorded(
        doctor_id=doctor_id,
        absence_id=absence.id,
        start_date=absence.start_date,
        end_date=absence.end_date,
        reason=absence.reason,
    )


def test_save_and_retrieve_absence(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAbsenceRepository(db_session)
    absence = make_absence()

    repository.save(doctor_id, absence)

    retrieved = repository.get_by_id(doctor_id, absence.id)
    absences = repository.list_by_doctor(doctor_id)

    assert retrieved is not None
    assert retrieved.id == absence.id
    assert retrieved.reason == absence.reason
    assert len(absences) == 1
    assert absences[0].id == absence.id


def test_record_with_event_persists_absence_and_outbox_event(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAbsenceRepository(db_session)
    absence = make_absence()
    event_data = make_event(doctor_id, absence)
    correlation_id = uuid4()

    repository.record_with_event(
        doctor_id,
        absence,
        event_data,
        correlation_id,
    )

    stored_absence = db_session.get(AbsenceModel, absence.id)
    outbox_events = db_session.scalars(
        select(OutboxEventModel).where(OutboxEventModel.aggregate_id == absence.id)
    ).all()

    assert stored_absence is not None
    assert len(outbox_events) == 1

    outbox_event = outbox_events[0]
    assert outbox_event.event_type == "DoctorAbsenceRecorded"
    assert outbox_event.event_version == 1
    assert outbox_event.aggregate_version == 1
    assert outbox_event.correlation_id == correlation_id
    assert outbox_event.producer == "doctor-availability-service"
    assert outbox_event.routing_key == "doctor.absence_recorded"
    assert outbox_event.status == "PENDING"
    assert outbox_event.attempts == 0
    assert outbox_event.payload == {
        "doctor_id": str(doctor_id),
        "absence_id": str(absence.id),
        "start_date": absence.start_date.isoformat(),
        "end_date": absence.end_date.isoformat(),
        "reason": absence.reason,
    }


def test_record_with_event_rolls_back_absence_if_outbox_insert_fails(session):
    db_session, doctor_id = session
    repository = SqlAlchemyAbsenceRepository(db_session)
    absence = make_absence()
    event_data = make_event(doctor_id, absence)

    def fail_outbox_insert(session, flush_context, instances):
        if any(isinstance(item, OutboxEventModel) for item in session.new):
            raise RuntimeError("Simulated outbox insert failure")

    event.listen(db_session, "before_flush", fail_outbox_insert)

    try:
        with pytest.raises(RuntimeError, match="Simulated outbox insert failure"):
            repository.record_with_event(
                doctor_id,
                absence,
                event_data,
                uuid4(),
            )
    finally:
        event.remove(db_session, "before_flush", fail_outbox_insert)

    absence_count = db_session.scalar(
        select(func.count())
        .select_from(AbsenceModel)
        .where(AbsenceModel.id == absence.id)
    )
    outbox_count = db_session.scalar(select(func.count()).select_from(OutboxEventModel))

    assert absence_count == 0
    assert outbox_count == 0
