import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.db import Base
from app.events import AppointmentEvent, DoctorAbsenceRecorded
from app.models import Channel, Notification, NotificationStatus as S, NotificationType as NT
from app.senders import InAppSender, SendError
from app.service import NotificationService

NOW = datetime.now(timezone.utc)


class FakeEmail:
    def __init__(self, fail: bool = False):
        self.fail, self.sent = fail, []

    async def send(self, n):
        if self.fail:
            raise SendError("smtp down")
        self.sent.append(n)


@pytest_asyncio.fixture
async def sessions():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def make_service(sessions, email=None, **kw):
    settings = Settings(reminder_offsets_hours="24,2", retry_base_delay_seconds=0, max_retries=3, **kw)
    return NotificationService(sessions, settings, {Channel.EMAIL: email or FakeEmail(), Channel.IN_APP: InAppSender()})


def appt_event(event_type="BOOKED", appt=None, start=None, email="pat@example.com"):
    return AppointmentEvent.model_validate({
        "eventId": str(uuid.uuid4()), "eventType": event_type, "occurredAt": NOW.isoformat(),
        "appointmentId": str(appt or uuid.uuid4()), "patientId": str(uuid.uuid4()),
        "patientEmail": email, "patientName": "Sara", "doctorId": str(uuid.uuid4()),
        "doctorName": "Benali", "startTime": (start or NOW + timedelta(days=3)).isoformat(),
    })


async def all_notifs(sessions):
    async with sessions() as s:
        return (await s.scalars(select(Notification))).all()


@pytest.mark.asyncio
async def test_booking_creates_confirmation_and_reminders(sessions):
    svc = make_service(sessions)
    await svc.on_appointment_event(appt_event())
    ns = await all_notifs(sessions)
    types = sorted((n.type, n.channel) for n in ns)
    # confirmation + 2 reminders, each on IN_APP and EMAIL
    assert len(ns) == 6
    assert types.count((NT.BOOKING_CONFIRMATION, Channel.EMAIL)) == 1
    assert types.count((NT.APPOINTMENT_REMINDER, Channel.IN_APP)) == 2


@pytest.mark.asyncio
async def test_no_email_without_address_and_no_past_reminders(sessions):
    svc = make_service(sessions)
    await svc.on_appointment_event(appt_event(start=NOW + timedelta(hours=5), email=None))
    ns = await all_notifs(sessions)
    assert all(n.channel == Channel.IN_APP for n in ns)
    # the 24h reminder is already in the past, only the 2h one is scheduled
    assert [n.type for n in ns].count(NT.APPOINTMENT_REMINDER) == 1


@pytest.mark.asyncio
async def test_duplicate_event_is_ignored(sessions):
    svc = make_service(sessions)
    ev = appt_event()
    assert await svc.on_appointment_event(ev) is True
    assert await svc.on_appointment_event(ev) is False
    assert len(await all_notifs(sessions)) == 6


@pytest.mark.asyncio
async def test_cancel_removes_pending_reminders(sessions):
    svc = make_service(sessions)
    appt = uuid.uuid4()
    await svc.on_appointment_event(appt_event(appt=appt))
    await svc.on_appointment_event(appt_event("CANCELLED", appt=appt))
    ns = await all_notifs(sessions)
    assert not [n for n in ns if n.type == NT.APPOINTMENT_REMINDER]
    assert len([n for n in ns if n.type == NT.CHANGE_ALERT]) == 2


@pytest.mark.asyncio
async def test_doctor_absence_cancellation_sends_absence_alert(sessions):
    svc = make_service(sessions)
    await svc.on_appointment_event(appt_event("CANCELLED_DOCTOR_ABSENT"))
    await svc.on_doctor_absence(DoctorAbsenceRecorded.model_validate({
        "eventId": str(uuid.uuid4()), "occurredAt": NOW.isoformat(), "doctorId": str(uuid.uuid4()),
        "doctorName": "Benali", "start": NOW.isoformat(), "end": (NOW + timedelta(days=1)).isoformat(),
    }))
    ns = await all_notifs(sessions)
    assert {n.type for n in ns} == {NT.ABSENCE_ALERT}
    assert len(ns) == 3   # patient in-app + email, doctor in-app


@pytest.mark.asyncio
async def test_dispatch_sends_only_due_notifications(sessions):
    email = FakeEmail()
    svc = make_service(sessions, email)
    await svc.on_appointment_event(appt_event())
    assert await svc.dispatch_pending() == 2           # only the confirmation is due now
    ns = await all_notifs(sessions)
    assert {n.type for n in ns if n.status == S.SENT} == {NT.BOOKING_CONFIRMATION}
    assert len(email.sent) == 1


@pytest.mark.asyncio
async def test_failed_email_is_retried_until_max(sessions):
    email = FakeEmail(fail=True)
    svc = make_service(sessions, email)
    await svc.on_appointment_event(appt_event())
    await svc.dispatch_pending()
    for _ in range(5):
        await svc.retry_failed()
    failed = [n for n in await all_notifs(sessions) if n.status == S.FAILED]
    assert len(failed) == 1 and failed[0].retry_count == 3   # stops at max_retries

    email.fail = False
    async with sessions() as s, s.begin():   # simulate an admin resetting the counter
        n = await s.get(Notification, failed[0].id)
        n.retry_count = 0
    assert await svc.retry_failed() == 1
    assert len(email.sent) == 1
