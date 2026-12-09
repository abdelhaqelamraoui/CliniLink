import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.consumer import Outcome, process_message
from app.contacts import Contact, ContactUnavailable
from app.db import Base
from app.events import EventEnvelope, Kind, event_kind
from app.models import Channel, Notification, NotificationStatus as S, NotificationType as NT
from app.senders import InAppSender, SendError
from app.service import NotificationService

PARIS = ZoneInfo("Europe/Paris")
PATIENT = uuid.UUID("00000000-0000-4000-8000-000000000001")
DOCTOR = uuid.UUID("00000000-0000-4000-8000-000000000002")


class FakeEmail:
    def __init__(self, fail: bool = False):
        self.fail, self.sent = fail, []

    async def send(self, n):
        if self.fail:
            raise SendError("smtp down")
        self.sent.append(n)


class FakeContacts:
    def __init__(self):
        self.people = {
            PATIENT: Contact(PATIENT, "patient@clinilink.test", "Sara", "Haddad"),
            DOCTOR: Contact(DOCTOR, "doctor@clinilink.test", "Youssef", "Benali"),
        }
        self.down = False

    async def get(self, user_id):
        if self.down:
            raise ContactUnavailable("user-auth-service down")
        return self.people.get(user_id)


@pytest_asyncio.fixture
async def sessions():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def make_service(sessions, email=None, contacts=None):
    settings = Settings(reminder_offsets_hours="24,2", retry_base_delay_seconds=0, max_retries=3)
    return NotificationService(sessions, settings, {Channel.EMAIL: email or FakeEmail(), Channel.IN_APP: InAppSender()},
                               contacts or FakeContacts())


def appointment_event(kind="booked", appt=None, start=None, version=1, patient=PATIENT, **extra) -> EventEnvelope:
    start = (start or datetime.now(timezone.utc) + timedelta(days=3)).astimezone(PARIS)
    payload = {"patient_id": str(patient), "doctor_id": str(DOCTOR), "facility_id": str(uuid.uuid4()),
               "resource_id": None, "appointment_date": start.date().isoformat(),
               "start_time": start.strftime("%H:%M"), "end_time": (start + timedelta(minutes=30)).strftime("%H:%M"),
               **extra}
    return EventEnvelope.model_validate({
        "event_id": str(uuid.uuid4()), "event_type": "Appointment" + kind.title().replace("_", ""),
        "aggregate_id": str(appt or uuid.uuid4()), "aggregate_version": version,
        "occurred_at": datetime.now(timezone.utc).isoformat(), "producer": "appointment-service",
        "payload": payload,
    })


async def handle(svc, kind: str, env: EventEnvelope) -> bool:
    return await svc.handle(Kind(f"appointment.{kind}"), env)


async def all_notifs(sessions):
    async with sessions() as s:
        return (await s.scalars(select(Notification))).all()


@pytest.mark.asyncio
async def test_booking_creates_confirmation_and_reminders(sessions):
    svc = make_service(sessions)
    await handle(svc, "booked", appointment_event())
    ns = await all_notifs(sessions)
    types = sorted((n.type, n.channel) for n in ns)
    # confirmation + 2 reminders, each on IN_APP and EMAIL
    assert len(ns) == 6
    assert types.count((NT.BOOKING_CONFIRMATION, Channel.EMAIL)) == 1
    assert types.count((NT.APPOINTMENT_REMINDER, Channel.IN_APP)) == 2
    confirmation = next(n for n in ns if n.type == NT.BOOKING_CONFIRMATION and n.channel == Channel.EMAIL)
    assert confirmation.recipient_email == "patient@clinilink.test"
    assert "Hello Sara" in confirmation.content and "Dr Benali" in confirmation.content


@pytest.mark.asyncio
async def test_unknown_patient_gets_in_app_only_and_no_past_reminders(sessions):
    svc = make_service(sessions)
    stranger = uuid.uuid4()
    await handle(svc, "booked", appointment_event(start=datetime.now(timezone.utc) + timedelta(hours=5),
                                                  patient=stranger))
    ns = await all_notifs(sessions)
    assert all(n.channel == Channel.IN_APP and n.recipient_id == stranger for n in ns)
    # the 24h reminder is already in the past, only the 2h one is scheduled
    assert [n.type for n in ns].count(NT.APPOINTMENT_REMINDER) == 1


@pytest.mark.asyncio
async def test_appointment_times_are_clinic_local(sessions):
    svc = make_service(sessions)
    start = datetime(2030, 7, 1, 10, 0, tzinfo=PARIS)  # 08:00 UTC in summer
    await handle(svc, "booked", appointment_event(start=start))
    reminders = sorted(n.scheduled_at for n in await all_notifs(sessions) if n.type == NT.APPOINTMENT_REMINDER)
    as_utc = sorted({r.replace(tzinfo=r.tzinfo or timezone.utc).astimezone(timezone.utc) for r in reminders})
    assert as_utc == [datetime(2030, 6, 30, 8, 0, tzinfo=timezone.utc), datetime(2030, 7, 1, 6, 0, tzinfo=timezone.utc)]


@pytest.mark.asyncio
async def test_duplicate_event_is_ignored(sessions):
    svc = make_service(sessions)
    ev = appointment_event()
    assert await handle(svc, "booked", ev) is True
    assert await handle(svc, "booked", ev) is False
    assert len(await all_notifs(sessions)) == 6


@pytest.mark.asyncio
async def test_an_older_version_is_ignored(sessions):
    svc = make_service(sessions)
    appt = uuid.uuid4()
    # the cancellation (version 2) arrives before the booking (version 1)
    assert await handle(svc, "cancelled", appointment_event(appt=appt, version=2)) is True
    assert await handle(svc, "booked", appointment_event(appt=appt, version=1)) is False
    ns = await all_notifs(sessions)
    assert {n.type for n in ns} == {NT.CHANGE_ALERT}


@pytest.mark.asyncio
async def test_cancel_removes_pending_reminders(sessions):
    svc = make_service(sessions)
    appt = uuid.uuid4()
    await handle(svc, "booked", appointment_event(appt=appt))
    await handle(svc, "cancelled", appointment_event(appt=appt, version=2))
    ns = await all_notifs(sessions)
    assert not [n for n in ns if n.type == NT.APPOINTMENT_REMINDER]
    assert len([n for n in ns if n.type == NT.CHANGE_ALERT]) == 2


@pytest.mark.asyncio
async def test_reschedule_replaces_reminders(sessions):
    svc = make_service(sessions)
    appt = uuid.uuid4()
    await handle(svc, "booked", appointment_event(appt=appt))
    later = datetime.now(timezone.utc) + timedelta(days=5)
    await handle(svc, "rescheduled", appointment_event(
        appt=appt, version=2, start=later, previous_appointment_date="2030-01-01",
        previous_start_time="09:00", previous_end_time="09:30"))
    ns = await all_notifs(sessions)
    reminders = [n for n in ns if n.type == NT.APPOINTMENT_REMINDER]
    assert len(reminders) == 4  # 2 new reminders x 2 channels, the old ones are gone
    alert = next(n for n in ns if n.type == NT.CHANGE_ALERT)
    assert "has been moved from" in alert.content


@pytest.mark.asyncio
async def test_check_in_ends_reminders_without_a_message(sessions):
    svc = make_service(sessions)
    appt = uuid.uuid4()
    await handle(svc, "booked", appointment_event(appt=appt))
    await handle(svc, "checked_in", appointment_event(appt=appt, version=2))
    ns = await all_notifs(sessions)
    assert {n.type for n in ns} == {NT.BOOKING_CONFIRMATION}


@pytest.mark.asyncio
async def test_doctor_absence_alerts_patient_and_doctor(sessions):
    svc = make_service(sessions)
    await handle(svc, "cancelled_doctor_absent", appointment_event(absence_id=str(uuid.uuid4())))
    absence = uuid.uuid4()
    await svc.handle(Kind.DOCTOR_ABSENCE_RECORDED, EventEnvelope.model_validate({
        "event_id": str(uuid.uuid4()), "event_type": "DoctorAbsenceRecorded", "aggregate_id": str(absence),
        "aggregate_version": 1, "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": {"absence_id": str(absence), "doctor_id": str(DOCTOR), "from_date": "2030-12-10",
                    "to_date": "2030-12-14", "reason": "Medical conference"},
    }))
    ns = await all_notifs(sessions)
    assert {n.type for n in ns} == {NT.ABSENCE_ALERT}
    assert len(ns) == 4   # patient in-app + email, doctor in-app + email
    doctor_email = next(n for n in ns if n.recipient_id == DOCTOR and n.channel == Channel.EMAIL)
    assert doctor_email.recipient_email == "doctor@clinilink.test"
    assert "Hello Dr Benali" in doctor_email.content


@pytest.mark.asyncio
async def test_report_created_tells_the_patient(sessions):
    svc = make_service(sessions)
    report = uuid.uuid4()
    await svc.handle(Kind.REPORT_CREATED, EventEnvelope.model_validate({
        "event_id": str(uuid.uuid4()), "event_type": "ReportCreated", "aggregate_id": str(report),
        "aggregate_version": 1, "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": {"report_id": str(report), "appointment_id": str(uuid.uuid4()),
                    "patient_id": str(PATIENT), "doctor_id": str(DOCTOR)},
    }))
    ns = await all_notifs(sessions)
    assert {(n.type, n.recipient_id) for n in ns} == {(NT.REPORT_AVAILABLE, PATIENT)}
    assert "Dr Benali has written the report" in ns[0].content


@pytest.mark.asyncio
async def test_dispatch_sends_only_due_notifications(sessions):
    email = FakeEmail()
    svc = make_service(sessions, email)
    await handle(svc, "booked", appointment_event())
    assert await svc.dispatch_pending() == 2           # only the confirmation is due now
    ns = await all_notifs(sessions)
    assert {n.type for n in ns if n.status == S.SENT} == {NT.BOOKING_CONFIRMATION}
    assert len(email.sent) == 1


@pytest.mark.asyncio
async def test_failed_email_is_retried_until_max(sessions):
    email = FakeEmail(fail=True)
    svc = make_service(sessions, email)
    await handle(svc, "booked", appointment_event())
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


# ------------------------------------------------------------------ consumer outcomes


@pytest.mark.asyncio
async def test_consumer_outcomes(sessions):
    contacts = FakeContacts()
    svc = make_service(sessions, contacts=contacts)
    ev = appointment_event()
    body = ev.model_dump_json().encode()

    assert await process_message(svc, b"not json", "appointment.booked") == Outcome.REJECT
    bad = appointment_event()
    bad.payload.pop("patient_id")
    assert await process_message(svc, bad.model_dump_json().encode(), "appointment.booked") == Outcome.REJECT

    contacts.down = True
    assert await process_message(svc, body, "appointment.booked") == Outcome.RETRY
    assert await all_notifs(sessions) == []

    contacts.down = False
    assert await process_message(svc, body, "appointment.booked") == Outcome.ACK
    assert await process_message(svc, body, "appointment.booked") == Outcome.IGNORED  # duplicate
    other = appointment_event()
    other.event_type = "SomethingElse"
    assert await process_message(svc, other.model_dump_json().encode(), "user.registered") == Outcome.IGNORED


def test_event_kind_from_routing_key_or_event_type():
    assert event_kind("appointment.auto_cancelled_late", None) is Kind.AUTO_CANCELLED_LATE
    assert event_kind(None, "AppointmentCancelledDoctorAbsent") is Kind.CANCELLED_DOCTOR_ABSENT
    assert event_kind(None, "DoctorAbsenceRecorded") is Kind.DOCTOR_ABSENCE_RECORDED
    assert event_kind(None, "ReportCreated") is Kind.REPORT_CREATED
    assert event_kind("doctor.rated", "DoctorRated") is None
