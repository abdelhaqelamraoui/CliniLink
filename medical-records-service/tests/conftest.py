import os
import uuid

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["MESSAGING_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.application.interfaces.appointment_service import AppointmentService  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.domain.value_objects.visit import Visit  # noqa: E402
from app.main import app  # noqa: E402
from app.presentation.dependencies.appointment_service import (  # noqa: E402
    get_appointment_service,
)
from tests.factories import DOCTOR, OTHER, PATIENT, visit  # noqa: E402

__all__ = ["DOCTOR", "OTHER", "PATIENT"]


class FakeAppointments(AppointmentService):
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, Visit] = {}

    def add(self, status: str = "COMPLETED", patient: uuid.UUID = PATIENT) -> uuid.UUID:
        v = visit(status, patient)
        self.items[v.id] = v
        return v.id

    def get(self, appointment_id: uuid.UUID, doctor_id: uuid.UUID) -> Visit | None:
        return self.items.get(appointment_id)


def fake_decode(token: str) -> dict:
    """Test tokens are "user-id|ROLE,ROLE"."""
    sub, roles = token.split("|")
    return {"sub": sub, "realm_access": {"roles": roles.split(",")}}


def bearer(user: uuid.UUID, roles: str = "PATIENT") -> dict:
    return {"Authorization": f"Bearer {user}|{roles}"}


@pytest.fixture
def appointments() -> FakeAppointments:
    return FakeAppointments()


@pytest.fixture
def client(appointments, monkeypatch):
    Base.metadata.create_all(engine)
    monkeypatch.setattr(auth, "decode", fake_decode)
    app.dependency_overrides[get_appointment_service] = lambda: appointments
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
