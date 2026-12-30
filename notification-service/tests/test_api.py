import uuid

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import router
from app.db import Base, get_session
from app.models import Channel, Notification, NotificationStatus, NotificationType

USER = uuid.uuid4()


@pytest_asyncio.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    async with sm() as s, s.begin():
        for channel, status in ((Channel.IN_APP, NotificationStatus.SENT),
                                (Channel.IN_APP, NotificationStatus.SENT),
                                (Channel.IN_APP, NotificationStatus.PENDING),
                                (Channel.EMAIL, NotificationStatus.SENT)):
            s.add(Notification(recipient_id=USER, type=NotificationType.BOOKING_CONFIRMATION,
                               channel=channel, content="c", status=status, retry_count=0))

    async def override():
        async with sm() as s:
            yield s

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c
    await engine.dispose()


@pytest.mark.asyncio
async def test_needs_the_user_set_by_the_gateway(client):
    assert (await client.get("/notifications")).status_code == 401


@pytest.mark.asyncio
async def test_lists_only_my_delivered_in_app_notifications(client):
    items = (await client.get("/notifications", headers={"X-User-Id": str(USER)})).json()
    assert len(items) == 2   # not the PENDING one, not the email
    assert (await client.get("/notifications", headers={"X-User-Id": str(uuid.uuid4())})).json() == []
    bad = await client.get("/notifications?limit=-1", headers={"X-User-Id": str(USER)})
    assert bad.status_code == 422
