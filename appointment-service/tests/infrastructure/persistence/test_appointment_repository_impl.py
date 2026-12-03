
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.domain.entities.appointment import Appointment
from app.domain.enums.appointment_status import AppointmentStatus
from app.domain.value_objects.money import Money
from app.infrastructure.persistence import Base
from app.infrastructure.persistence.appointment_model import AppointmentModel
from app.infrastructure.persistence.appointment_repository_impl import (
    SqlAlchemyAppointmentRepository,
)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def create_appointment_model(
    *,
    status: str = "RESERVED",
    price_amount: Decimal | None = Decimal("45.00"),
    price_currency: str | None = "EUR",
    version: int = 3,
) -> AppointmentModel:
    return AppointmentModel(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2026, 12, 10, 10, 30, tzinfo=timezone.utc),
        price_amount=price_amount,
        price_currency=price_currency,
        status=status,
        version=version,
    )


def create_domain_appointment() -> Appointment:
    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2026, 12, 10, 10, 30, tzinfo=timezone.utc),
        price=Money(
            amount=Decimal("45.00"),
            currency="EUR",
        ),
    )
    appointment.transition_to(AppointmentStatus.RESERVED)
    return appointment


def test_to_domain_converts_model_into_appointment():
    model = create_appointment_model()

    appointment = SqlAlchemyAppointmentRepository._to_domain(model)

    assert isinstance(appointment, Appointment)
    assert appointment.id == model.id
    assert appointment.patient_id == model.patient_id
    assert appointment.doctor_id == model.doctor_id
    assert appointment.facility_id == model.facility_id
    assert appointment.start_at == model.start_at
    assert appointment.end_at == model.end_at
    assert appointment.status == AppointmentStatus.RESERVED
    assert appointment.version == 3


def test_to_domain_preserves_money_value():
    model = create_appointment_model(
        price_amount=Decimal("45.00"),
        price_currency="EUR",
    )

    appointment = SqlAlchemyAppointmentRepository._to_domain(model)

    assert appointment.price == Money(
        amount=Decimal("45.00"),
        currency="EUR",
    )


def test_to_domain_handles_missing_price():
    model = create_appointment_model(
        status="REJECTED",
        price_amount=None,
        price_currency=None,
    )

    appointment = SqlAlchemyAppointmentRepository._to_domain(model)

    assert appointment.price is None
    assert appointment.status == AppointmentStatus.REJECTED


def test_to_domain_preserves_terminal_status_and_version():
    model = create_appointment_model(
        status="CANCELLED",
        version=5,
    )

    appointment = SqlAlchemyAppointmentRepository._to_domain(model)

    assert appointment.status == AppointmentStatus.CANCELLED
    assert appointment.version == 5


def test_to_model_converts_appointment_into_model():
    appointment = create_domain_appointment()

    model = SqlAlchemyAppointmentRepository._to_model(appointment)

    assert isinstance(model, AppointmentModel)
    assert model.id == appointment.id
    assert model.patient_id == appointment.patient_id
    assert model.doctor_id == appointment.doctor_id
    assert model.facility_id == appointment.facility_id
    assert model.status == "RESERVED"
    assert model.price_amount == Decimal("45.00")
    assert model.price_currency == "EUR"
    assert model.version == 1


def test_to_model_handles_missing_price():
    appointment = Appointment(
        id=uuid4(),
        patient_id=uuid4(),
        doctor_id=uuid4(),
        facility_id=uuid4(),
        start_at=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        end_at=datetime(2026, 12, 10, 10, 30, tzinfo=timezone.utc),
        price=None,
    )

    model = SqlAlchemyAppointmentRepository._to_model(appointment)

    assert model.price_amount is None
    assert model.price_currency is None
    assert model.status == "REQUESTED"


def test_save_inserts_new_appointment(db_session):
    appointment = create_domain_appointment()
    repository = SqlAlchemyAppointmentRepository(db_session)

    repository.save(appointment)

    saved_model = db_session.get(AppointmentModel, appointment.id)

    assert saved_model is not None
    assert saved_model.patient_id == appointment.patient_id
    assert saved_model.doctor_id == appointment.doctor_id
    assert saved_model.status == "RESERVED"
    assert saved_model.price_amount == Decimal("45.00")
    assert saved_model.price_currency == "EUR"
    assert saved_model.version == 1


def test_save_updates_existing_appointment(db_session):
    appointment = create_domain_appointment()
    repository = SqlAlchemyAppointmentRepository(db_session)

    repository.save(appointment)

    cancelled_by = uuid4()
    appointment.cancel(
        reason="Patient requested cancellation",
        cancelled_by=cancelled_by,
    )

    repository.save(appointment)

    saved_model = db_session.get(AppointmentModel, appointment.id)

    assert saved_model is not None
    assert saved_model.status == "CANCELLED"
    assert saved_model.cancellation_reason == "Patient requested cancellation"
    assert saved_model.cancelled_by == cancelled_by
    assert saved_model.version == 2



def test_get_by_id_returns_none_for_unknown_id(db_session):
    repository = SqlAlchemyAppointmentRepository(db_session)

    retrieved = repository.get_by_id(uuid4())

    assert retrieved is None