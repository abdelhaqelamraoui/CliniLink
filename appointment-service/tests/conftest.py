"""Tests run on SQLite in memory with a fake doctor-availability-service and fake
tokens: no PostgreSQL, broker, Keycloak or other service needed.
"""

import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["MESSAGING_ENABLED"] = "false"
os.environ["JOBS_ENABLED"] = "false"
os.environ["AUTH_JWKS_URL"] = "http://keycloak.test/certs"

from datetime import date, datetime, time, timedelta  # noqa: E402
from decimal import Decimal  # noqa: E402
from uuid import UUID, uuid4  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.application.dto.availability_result import AvailabilityResult  # noqa: E402
from app.application.interfaces.availability_service import AvailabilityService  # noqa: E402
from app.application.policy import SchedulingPolicy  # noqa: E402
from app.domain.value_objects.money import Money  # noqa: E402
from app.infrastructure.persistence.appointment_model import OutboxModel  # noqa: E402
from app.infrastructure.persistence.base import Base  # noqa: E402
from app.infrastructure.persistence.database import SessionLocal, engine  # noqa: E402
from app.infrastructure.persistence.sqlalchemy_unit_of_work import (  # noqa: E402
    SqlAlchemyUnitOfWork,
)

PARIS = ZoneInfo("Europe/Paris")
MONDAY = date(2030, 1, 7)
DOCTOR = UUID("00000000-0000-4000-8000-000000000002")
FACILITY = UUID("00000000-0000-4000-8000-004000000001")
PATIENT = UUID("00000000-0000-4000-8000-000000000001")


def at(hour: int, minute: int = 0, day: date = MONDAY) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=PARIS)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


class FakeAvailability(AvailabilityService):
    """Doctor works 09:00-17:00 in 30-minute slots, except on ``absent`` days."""

    def __init__(self) -> None:
        self.absent: set[date] = set()
        self.calls: list[tuple] = []
        self.down = False

    def check_availability(self, doctor_id, day, start) -> AvailabilityResult:
        from app.application.exceptions.doctor_unavailable_error import (
            AvailabilityServiceUnavailableError,
        )

        self.calls.append((doctor_id, day, start))
        if self.down:
            raise AvailabilityServiceUnavailableError("down")
        if day in self.absent:
            return AvailabilityResult(is_available=False, reason="DOCTOR_ABSENT")
        if not (time(9) <= start < time(17)) or start.minute not in (0, 30):
            return AvailabilityResult(
                is_available=False, reason="OUTSIDE_WORKING_HOURS"
            )
        end = (datetime.combine(day, start) + timedelta(minutes=30)).time()
        return AvailabilityResult(
            is_available=True,
            end_time=end,
            facility_id=FACILITY,
            consultation_price=Money(Decimal("50.00"), "EUR"),
            doctor_name="Dr Daniel Lefevre",
            specialty="cardiology",
            facility_name="Clinique Pau Centre",
        )


@pytest.fixture
def clock() -> Clock:
    return Clock(at(8))  # Monday 08:00, clinic time


@pytest.fixture
def policy(clock) -> SchedulingPolicy:
    return SchedulingPolicy(clinic_tz=PARIS, clock=clock)


@pytest.fixture
def availability() -> FakeAvailability:
    return FakeAvailability()


@pytest.fixture
def db():
    Base.metadata.create_all(engine)
    yield SessionLocal
    Base.metadata.drop_all(engine)


@pytest.fixture
def uow(db):
    session = db()
    yield SqlAlchemyUnitOfWork(session)
    session.close()


def outbox(db) -> list[OutboxModel]:
    with db() as s:
        return list(
            s.scalars(select(OutboxModel).order_by(OutboxModel.created_at)).all()
        )


def new_id() -> UUID:
    return uuid4()
