"""Bookings on PostgreSQL: the overlap rule and simultaneous requests, which SQLite
cannot show."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select, text

from app.application.dto.availability_result import AvailabilityResult
from app.application.dto.viewer import Viewer
from app.application.exceptions.appointment_exceptions import SlotTakenError
from app.application.use_cases.cancel_appointment import CancelAppointmentUseCase
from app.application.use_cases.create_appointment import (
    CreateAppointmentRequest,
    CreateAppointmentUseCase,
)
from app.application.use_cases.reschedule_appointment import (
    RescheduleAppointmentUseCase,
)
from app.domain.value_objects.money import Money
from app.infrastructure.persistence.appointment_model import (
    AppointmentModel,
    OutboxModel,
)
from app.infrastructure.persistence.sqlalchemy_unit_of_work import SqlAlchemyUnitOfWork
from tests.conftest import DOCTOR, FACILITY, PATIENT, at
from tests.integration.conftest import alembic, migrate


class Slots:
    """Every slot is bookable and lasts ``minutes``. With a barrier, both requests pass
    the checks before either writes."""

    def __init__(self, minutes: int = 30, barrier: threading.Barrier | None = None):
        self.minutes, self.barrier = minutes, barrier

    def check_availability(self, doctor_id, day, start) -> AvailabilityResult:
        if self.barrier:
            self.barrier.wait(timeout=10)
        end = datetime.combine(day, start) + timedelta(minutes=self.minutes)
        return AvailabilityResult(
            is_available=True,
            end_time=end.time(),
            facility_id=FACILITY,
            consultation_price=Money(Decimal("50.00"), "EUR"),
            doctor_name="Dr Daniel Lefevre",
            specialty="cardiology",
            facility_name="Clinique Pau Centre",
        )


@pytest.fixture
def book(sessions, policy):
    def _book(start, minutes=30, doctor=DOCTOR, patient=None, key=None, barrier=None):
        with sessions() as s:
            return CreateAppointmentUseCase(
                SqlAlchemyUnitOfWork(s), Slots(minutes, barrier), policy
            ).execute(
                CreateAppointmentRequest(
                    patient or uuid4(), "Amine", doctor, start, idempotency_key=key
                )
            )

    return _book


def count(sessions, model) -> int:
    with sessions() as s:
        return s.scalar(select(func.count()).select_from(model))


def outcomes(*calls) -> list:
    """Run the calls at the same time; the result of each, or its exception."""

    def run(call):
        try:
            return call()
        except Exception as e:
            return e

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def test_migrations_match_the_models_and_can_be_undone(database_url):
    migrate(database_url, "upgrade", "head")
    migrate(database_url, "check")
    migrate(database_url, "downgrade", "base")
    migrate(database_url, "upgrade", "head")


def test_overlapping_appointments_are_refused(book, sessions):
    book(at(9, 30), 30)
    for start, minutes in ((at(9, 45), 45), (at(9), 45), (at(9), 120), (at(9, 40), 10)):
        with pytest.raises(SlotTakenError):
            book(start, minutes)
    assert count(sessions, AppointmentModel) == count(sessions, OutboxModel) == 1


def test_adjacent_slots_and_other_doctors_are_accepted(book, sessions):
    book(at(9, 30), 30)
    book(at(9), 30)
    book(at(10), 30)
    book(at(9, 45), 30, doctor=uuid4())
    assert count(sessions, AppointmentModel) == 4


def test_a_cancelled_appointment_frees_its_time(book, sessions, policy):
    first = book(at(10, 30), 30, patient=PATIENT)
    with sessions() as s:
        CancelAppointmentUseCase(SqlAlchemyUnitOfWork(s), policy).execute(
            first.id, Viewer(PATIENT, frozenset({"PATIENT"}))
        )
    book(at(10, 45), 30)


def test_rescheduling_onto_an_overlap_is_refused(book, sessions, policy):
    book(at(14), 30)
    moved = book(at(16), 30, patient=PATIENT)
    with sessions() as s, pytest.raises(SlotTakenError):
        RescheduleAppointmentUseCase(
            SqlAlchemyUnitOfWork(s), Slots(45), policy
        ).execute(moved.id, at(13, 30), Viewer(PATIENT, frozenset({"PATIENT"})))
    with sessions() as s:
        assert s.get(AppointmentModel, moved.id).start_at == at(16)


@pytest.mark.parametrize("second", [at(9), at(9, 15)], ids=["same start", "overlap"])
def test_two_patients_at_the_same_moment_one_booking(book, sessions, second):
    for n in range(10):
        doctor, barrier = uuid4(), threading.Barrier(2)
        results = outcomes(
            lambda d=doctor, b=barrier: book(at(9), doctor=d, barrier=b),
            lambda d=doctor, b=barrier: book(second, doctor=d, barrier=b),
        )
        assert sorted(type(r).__name__ for r in results) == [
            "Appointment",
            "SlotTakenError",
        ]
        assert count(sessions, AppointmentModel) == n + 1


def test_the_same_request_twice_at_once_returns_one_booking(book, sessions):
    for n in range(10):
        doctor, barrier = uuid4(), threading.Barrier(2)

        def send(d=doctor, b=barrier, key=f"k-{n}"):
            return book(at(9), doctor=d, patient=PATIENT, key=key, barrier=b)

        first, second = outcomes(send, send)
        assert first.id == second.id
        assert count(sessions, AppointmentModel) == n + 1
        assert count(sessions, OutboxModel) == n + 1


def test_the_migration_names_existing_overlaps(database_url):
    migrate(database_url, "upgrade", "0001")
    ids = [uuid4(), uuid4()]
    engine = create_engine(database_url)
    with engine.begin() as c:
        for id, start in zip(ids, (at(9, 30), at(9, 45)), strict=True):
            c.execute(
                text(
                    "INSERT INTO appointments (id, patient_id, doctor_id, facility_id,"
                    " start_at, end_at, price_amount, price_currency, status,"
                    " patient_name, doctor_name, specialty, facility_name, version,"
                    " created_at, updated_at) VALUES (:id, :id, :doctor, :id, :start,"
                    " :end, 50, 'EUR', 'CONFIRMED', '', '', '', '', 1, now(), now())"
                ),
                {
                    "id": id,
                    "doctor": DOCTOR,
                    "start": start,
                    "end": start + timedelta(minutes=30),
                },
            )
    failed = alembic(database_url, "upgrade", "head")
    assert failed.returncode != 0
    assert all(str(id) in failed.stderr for id in ids)
    with engine.begin() as c:
        c.execute(
            text("UPDATE appointments SET status = 'CANCELLED' WHERE id = :id"),
            {"id": ids[0]},
        )
    migrate(database_url, "upgrade", "head")
    engine.dispose()
