import os
import uuid
from datetime import date

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["MESSAGING_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.api import appointment_client  # noqa: E402
from app.appointments import AppointmentInfo  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

PATIENT = uuid.UUID("00000000-0000-4000-8000-000000000001")
OTHER = uuid.UUID("00000000-0000-4000-8000-000000000009")
DOCTOR = uuid.UUID("00000000-0000-4000-8000-000000000002")


class FakeAppointments:
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, AppointmentInfo] = {}

    def add(self, status: str = "COMPLETED", patient: uuid.UUID = PATIENT) -> uuid.UUID:
        i = uuid.uuid4()
        self.items[i] = AppointmentInfo(
            i,
            patient,
            DOCTOR,
            status,
            date(2030, 1, 7),
            patient_name="Amine Rahmani",
            doctor_name="Dr Daniel Lefevre",
            specialty="cardiology",
            facility_name="Clinique Pau Centre",
        )
        return i

    def get(self, appointment_id: uuid.UUID) -> AppointmentInfo | None:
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
    app.dependency_overrides[appointment_client] = lambda: appointments
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
