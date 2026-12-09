import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.infrastructure.persistence.base import Base
from app.infrastructure.persistence.database import SessionLocal, engine
from app.infrastructure.seed import seed_dev_data
from app.main import app
from app.presentation.api import auth

DEV_DOCTOR = uuid.UUID("00000000-0000-4000-8000-000000000002")
OTHER_DOCTOR = uuid.UUID("00000000-0000-4000-8000-002000000002")
INACTIVE_DOCTOR = uuid.UUID("00000000-0000-4000-8000-002000000008")
PAU = uuid.UUID("00000000-0000-4000-8000-004000000001")


def fake_decode(token: str) -> dict:
    """Test tokens: "<user id>|<ROLE,ROLE>|<client id>"."""
    user, roles, client = (token.split("|") + ["", ""])[:3]
    if user == "bad":
        raise auth.Unauthenticated("invalid token")
    return {
        "sub": user,
        "realm_access": {"roles": [r for r in roles.split(",") if r]},
        "azp": client or "clinilink-web",
    }


def bearer(user: uuid.UUID | str, roles: str = "", client: str = "") -> dict:
    return {"Authorization": f"Bearer {user}|{roles}|{client}"}


@pytest.fixture
def db():
    Base.metadata.create_all(engine)
    seed_dev_data(SessionLocal)
    yield SessionLocal
    Base.metadata.drop_all(engine)


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(auth, "decode", fake_decode)
    with TestClient(app) as c:
        yield c


def next_weekday(weekday: int, weeks_ahead: int = 1) -> date:
    """A date with this ISO weekday, at least a week from today."""
    d = date.today() + timedelta(days=7 * weeks_ahead)
    return d + timedelta(days=(weekday - d.isoweekday()) % 7)
