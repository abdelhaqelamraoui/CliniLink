import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import admin, router
from app.auth import Principal, current_principal
from app.db import Base, get_session
from app.models import Channel, Notification, NotificationStatus, NotificationType
from fastapi import FastAPI, Header, HTTPException

USER = uuid.uuid4()


async def fake_principal(authorization: str | None = Header(default=None)) -> Principal:
    """Test tokens look like "Bearer <user id>:<ROLE,ROLE>"; signature checks are tested elsewhere."""
    if not authorization:
        raise HTTPException(401, "missing bearer token")
    user, _, roles = authorization.removeprefix("Bearer ").partition(":")
    return Principal(user_id=uuid.UUID(user), roles=frozenset(r for r in roles.split(",") if r))


def bearer(user: uuid.UUID, roles: str = "PATIENT") -> dict:
    return {"Authorization": f"Bearer {user}:{roles}"}


@pytest_asyncio.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    async with sm() as s, s.begin():
        for status in (NotificationStatus.SENT, NotificationStatus.SENT, NotificationStatus.PENDING):
            s.add(Notification(recipient_id=USER, type=NotificationType.BOOKING_CONFIRMATION,
                               channel=Channel.IN_APP, subject="s", content="c", status=status,
                               retry_count=0, sent_at=datetime.now(timezone.utc)))

    async def override():
        async with sm() as s:
            yield s

    app = FastAPI()
    app.include_router(router)
    app.include_router(admin)
    app.dependency_overrides[get_session] = override
    app.dependency_overrides[current_principal] = fake_principal
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    await engine.dispose()


@pytest.mark.asyncio
async def test_requires_a_token(client):
    assert (await client.get("/notifications")).status_code == 401


@pytest.mark.asyncio
async def test_list_and_mark_read(client):
    h = bearer(USER)
    items = (await client.get("/notifications", headers=h)).json()
    assert len(items) == 2   # PENDING ones are not visible yet
    assert (await client.get("/notifications/unread-count", headers=h)).json() == {"unread": 2}

    r = await client.patch(f"/notifications/{items[0]['id']}/read", headers=h)
    assert r.status_code == 200 and r.json()["read_at"]
    assert (await client.get("/notifications/unread-count", headers=h)).json() == {"unread": 1}

    other = bearer(uuid.uuid4())
    assert (await client.patch(f"/notifications/{items[1]['id']}/read", headers=other)).status_code == 404


@pytest.mark.asyncio
async def test_admin_requires_staff_role(client):
    assert (await client.get("/admin/notifications")).status_code == 401
    assert (await client.get("/admin/notifications", headers=bearer(USER))).status_code == 403
    r = await client.get("/admin/notifications?status=PENDING", headers=bearer(uuid.uuid4(), "ADMIN"))
    assert r.status_code == 200 and len(r.json()) == 1
