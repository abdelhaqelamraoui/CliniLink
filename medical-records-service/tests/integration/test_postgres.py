"""Migrations, concurrency and locking on PostgreSQL (SQLite cannot show them)."""

import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session

from app import auth, consumer, relay
from app.application import events
from app.application.dto.viewer import Viewer
from app.application.interfaces.appointment_service import AppointmentService
from app.application.use_cases.create_report import CreateReportRequest, CreateReportUseCase
from app.consumer import Outcome, process
from app.db import get_db
from app.domain.entities.medical_report import MedicalReport
from app.domain.exceptions.report_exceptions import ReportExistsError
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork
from app.main import app
from app.models import CompletedVisitModel, OutboxModel, ProcessedEventModel, ReportModel
from app.presentation.dependencies.appointment_service import get_appointment_service
from tests.conftest import bearer, fake_decode
from tests.factories import DOCTOR, PATIENT, visit
from tests.infrastructure.test_consumer import event
from tests.infrastructure.test_relay import Exchange
from tests.integration.conftest import alembic

NEW_COLUMNS = {"follow_up_recommended", "doctor_notes"}


def test_the_migrations_match_the_models(database_url):
    alembic(database_url, "upgrade", "head")
    assert "No new upgrade operations detected" in alembic(database_url, "check")


def test_a_report_written_before_the_migration_is_kept(database_url):
    alembic(database_url, "upgrade", "0001")
    engine = create_engine(database_url)
    report_id = uuid4()
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO reports VALUES (:id, :appointment, :patient, :doctor, 'Amine', 'Dr L',"
                " 'cardiology', 'Pau', '2029-12-01', :diagnosis, 'Rest', 'See you', now())"
            ),
            {
                "id": report_id,
                "appointment": uuid4(),
                "patient": PATIENT,
                "doctor": DOCTOR,
                "diagnosis": "x" * 5000,  # allowed then, longer than the limit now
            },
        )

    def columns() -> set[str]:
        return {c["name"] for c in inspect(engine).get_columns("reports")}

    alembic(database_url, "upgrade", "head")
    assert columns() >= NEW_COLUMNS
    with engine.connect() as c:
        report = SqlAlchemyUnitOfWork(Session(c)).report_repository.get_by_id(report_id)
    assert len(report.diagnosis) == 5000 and report.notes == "See you"
    assert report.follow_up_recommended is None and report.doctor_notes is None

    alembic(database_url, "downgrade", "0001")
    assert not columns() & NEW_COLUMNS
    with engine.connect() as c:
        assert c.scalar(select(func.count()).select_from(ReportModel.__table__)) == 1
    alembic(database_url, "upgrade", "head")
    alembic(database_url, "downgrade", "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()


def test_two_simultaneous_submissions_give_one_report(sessions):
    v = visit()
    both_checked = threading.Barrier(2, timeout=10)

    class Appointments(AppointmentService):
        def get(self, appointment_id, doctor_id):
            both_checked.wait()  # both have seen "no report yet"
            return v

    def submit(_) -> str:
        with sessions() as db:
            use_case = CreateReportUseCase(SqlAlchemyUnitOfWork(db), Appointments())
            try:
                use_case.execute(
                    CreateReportRequest(v.id, "Mild hypertension"),
                    Viewer(DOCTOR, frozenset({"DOCTOR"})),
                )
            except ReportExistsError:
                return "exists"
            return "written"

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, range(2))) == ["exists", "written"]
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(ReportModel)) == 1
        assert db.scalar(select(func.count()).select_from(OutboxModel)) == 1


def test_the_api_on_postgresql(sessions, monkeypatch):
    v = visit()

    class Appointments(AppointmentService):
        def get(self, appointment_id, doctor_id):
            return v if appointment_id == v.id else None

    def database():
        with sessions() as db:
            yield db

    monkeypatch.setattr(auth, "decode", fake_decode)
    monkeypatch.setitem(app.dependency_overrides, get_appointment_service, Appointments)
    monkeypatch.setitem(app.dependency_overrides, get_db, database)
    client = TestClient(app)
    body = {
        "appointment_id": str(v.id),
        "diagnosis": "Hypertension légère, à surveiller",
        "prescription": "Amlodipine 5 mg",
        "doctor_notes": "Private",
        "follow_up_recommended": False,
    }
    doctor = bearer(DOCTOR, "DOCTOR")
    created = client.post("/api/v1/reports", json=body, headers=doctor)
    assert created.status_code == 201, created.text
    again = client.post("/api/v1/reports", json=body, headers=doctor)
    assert again.status_code == 409 and again.json()["code"] == "REPORT_EXISTS"
    (mine,) = client.get("/api/v1/patients/me/reports", headers=bearer(PATIENT)).json()
    assert mine["diagnosis"] == body["diagnosis"]
    assert mine["followUpRecommended"] is False and mine["doctorNotes"] is None


def test_the_same_event_on_two_replicas_is_recorded_once(sessions, monkeypatch):
    monkeypatch.setattr(consumer, "SessionLocal", sessions)
    body = json.dumps(event(uuid4())).encode()
    with ThreadPoolExecutor(4) as pool:
        outcomes = list(pool.map(lambda _: process(body, "appointment.completed"), range(4)))
    assert outcomes.count(Outcome.ACK) == 1 and outcomes.count(Outcome.IGNORED) == 3
    with sessions() as db:
        assert db.scalar(select(func.count()).select_from(CompletedVisitModel)) == 1
        assert db.scalar(select(func.count()).select_from(ProcessedEventModel)) == 1


def test_two_relays_do_not_publish_the_same_event(sessions, monkeypatch):
    monkeypatch.setattr(relay, "SessionLocal", sessions)
    with sessions() as db:
        uow = SqlAlchemyUnitOfWork(db)
        for _ in range(60):  # more than one batch
            report = MedicalReport.write(visit(), diagnosis="Mild hypertension")
            uow.report_repository.add(report)
            uow.record_event(events.CREATED, report, events.payload(report))
        uow.commit()

    class Slow(Exchange):
        async def publish(self, message, routing_key):
            await asyncio.sleep(0.005)
            await super().publish(message, routing_key)

    async def both() -> tuple[list, list[int]]:
        exchange = Slow()
        counts = await asyncio.gather(
            relay.publish_pending(exchange), relay.publish_pending(exchange)
        )
        return exchange.sent, counts

    sent, counts = asyncio.run(both())
    assert sorted(counts) == [10, 50]
    assert len({m.message_id for _, m in sent}) == 60


def test_pending_visits_on_postgresql(sessions):
    with sessions() as db:
        waiting = CompletedVisitModel(
            appointment_id=uuid4(),
            patient_id=PATIENT,
            doctor_id=DOCTOR,
            visit_date=date(2030, 1, 7),
            completed_at=datetime.now(UTC),
        )
        db.add(waiting)
        db.commit()
        pending = SqlAlchemyUnitOfWork(db).completed_visit_repository.find_without_report(DOCTOR)
        assert [p.appointment_id for p in pending] == [waiting.appointment_id]
