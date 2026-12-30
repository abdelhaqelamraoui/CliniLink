from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.application import events
from app.db import Base, SessionLocal, engine
from app.domain.entities.medical_report import MedicalReport
from app.domain.exceptions.report_exceptions import ReportExistsError
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork
from app.models import CompletedVisitModel, OutboxModel, ReportModel
from tests.contracts import validate
from tests.factories import DOCTOR, OTHER, PATIENT, visit


@pytest.fixture
def uow():
    Base.metadata.create_all(engine)
    session = SessionLocal()
    yield SqlAlchemyUnitOfWork(session)
    session.close()
    Base.metadata.drop_all(engine)


def written(day: date = date(2030, 1, 7), patient=PATIENT) -> MedicalReport:
    return MedicalReport.write(visit(patient=patient, day=day), diagnosis="Mild hypertension")


def test_a_report_is_stored_and_rebuilt(uow):
    report = written()
    uow.report_repository.add(report)
    uow.commit()
    uow.session.expunge_all()
    stored = uow.report_repository.get_by_id(report.id)
    # SQLite keeps no time zone.
    assert replace(stored, created_at=stored.created_at.replace(tzinfo=UTC)) == report
    assert uow.report_repository.exists_for_appointment(report.appointment_id)
    assert not uow.report_repository.exists_for_appointment(uuid4())
    assert uow.report_repository.get_by_id(uuid4()) is None


def test_lists_are_filtered_and_latest_first(uow):
    old, new, other = written(date(2030, 1, 7)), written(date(2030, 2, 1)), written(patient=OTHER)
    for report in (old, new, other):
        uow.report_repository.add(report)
    mine = uow.report_repository.find_by_patient_id(PATIENT)
    assert [r.id for r in mine] == [new.id, old.id]
    assert len(uow.report_repository.find_by_doctor_id(DOCTOR)) == 3
    assert uow.report_repository.find_by_doctor_id(OTHER) == []


def test_a_second_report_for_the_appointment_is_refused(uow):
    first = written()
    uow.report_repository.add(first)
    uow.commit()
    with pytest.raises(ReportExistsError):
        uow.report_repository.add(replace(first, id=uuid4()))


def test_another_database_error_is_not_reported_as_a_duplicate(uow):
    first = written()
    uow.report_repository.add(first)
    uow.commit()
    uow.session.expunge_all()
    with pytest.raises(IntegrityError):  # same primary key, another appointment
        uow.report_repository.add(replace(first, appointment_id=uuid4()))


def test_the_report_and_its_event_roll_back_together(uow):
    report = written()
    uow.report_repository.add(report)
    uow.record_event(events.CREATED, report, events.payload(report), "req-1")
    uow.rollback()
    assert uow.session.scalars(select(ReportModel)).all() == []
    assert uow.session.scalars(select(OutboxModel)).all() == []


def test_the_event_follows_the_contract(uow):
    report = written()
    uow.report_repository.add(report)
    uow.record_event(events.CREATED, report, events.payload(report), "req-1")
    uow.commit()
    row = uow.session.scalars(select(OutboxModel)).one()
    validate(row.envelope, "report/report-created.schema.json")
    assert row.routing_key == "report.created" and row.envelope["event_type"] == "ReportCreated"
    assert row.envelope["correlation_id"] == "req-1"


def test_visits_with_a_report_are_not_pending(uow):
    report = written()
    waiting = uuid4()
    for appointment_id in (report.appointment_id, waiting):
        uow.session.add(
            CompletedVisitModel(
                appointment_id=appointment_id,
                patient_id=PATIENT,
                doctor_id=DOCTOR,
                visit_date=date(2030, 1, 7),
                completed_at=datetime.now(UTC),
            )
        )
    uow.report_repository.add(report)
    pending = uow.completed_visit_repository.find_without_report(DOCTOR)
    assert [v.appointment_id for v in pending] == [waiting]
    assert uow.completed_visit_repository.find_without_report(OTHER) == []
