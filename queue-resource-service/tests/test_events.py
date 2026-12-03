import uuid

from sqlalchemy import select

from app.consumer import Outcome, process_message
from app.db import SessionLocal
from app.models import EntryStatus, ProcessedEvent, Queue, QueueEntry, QueueType
from tests.conftest import DAY, booked, event


async def entries_of(appointment_id):
    async with SessionLocal() as s:
        rows = await s.execute(select(QueueEntry, Queue).join(Queue).where(QueueEntry.appointment_id == appointment_id))
        return [(e.status, q.type, q.owner_id, str(q.date)) for e, q in rows.all()]


async def test_booking_adds_patient_to_doctor_and_resource_queues():
    appt, patient, doctor, room = (uuid.uuid4() for _ in range(4))
    outcome, keys = await process_message(*booked(appt, 1, patient, doctor, "10:00", resource_id=room))
    assert outcome == Outcome.ACK and len(keys) == 2
    assert sorted(await entries_of(appt)) == sorted([
        (EntryStatus.WAITING, QueueType.DOCTOR, doctor, DAY),
        (EntryStatus.WAITING, QueueType.RESOURCE, room, DAY),
    ])


async def test_same_event_delivered_twice_is_applied_once():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    msg = booked(appt, 1, patient, doctor, "10:00", event_id=uuid.uuid4())
    assert (await process_message(*msg))[0] == Outcome.ACK
    assert (await process_message(*msg))[0] == Outcome.DUPLICATE
    assert len(await entries_of(appt)) == 1


async def test_cancellation_removes_entry():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    outcome, _ = await process_message(*event("cancelled", appt, 2))
    assert outcome == Outcome.ACK
    assert (await entries_of(appt))[0][0] == EntryStatus.REMOVED


async def test_out_of_order_events_keep_the_latest_state():
    """Cancellation (v2) arrives before the booking (v1): the patient must not appear in the queue."""
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*event("cancelled", appt, 2))
    outcome, _ = await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    assert outcome == Outcome.ACK
    assert await entries_of(appt) == []


async def test_reschedule_to_another_day_moves_the_entry():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    await process_message(*event("rescheduled", appt, 2, patient_id=patient, doctor_id=doctor,
                                 appointment_date="2026-11-12", start_time="09:00"))
    assert sorted(await entries_of(appt), key=lambda r: r[3]) == [
        (EntryStatus.REMOVED, QueueType.DOCTOR, doctor, DAY),
        (EntryStatus.WAITING, QueueType.DOCTOR, doctor, "2026-11-12"),
    ]


async def test_completed_marks_entry_done():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    await process_message(*event("completed", appt, 2))
    assert (await entries_of(appt))[0][0] == EntryStatus.DONE


async def test_malformed_messages_are_rejected_to_dead_letter_queue():
    assert (await process_message(b"not json", "appointment.booked"))[0] == Outcome.REJECT
    # booked event missing doctor_id / date / time
    assert (await process_message(*event("booked", uuid.uuid4(), 1, patient_id=uuid.uuid4())))[0] == Outcome.REJECT


async def test_unrelated_event_is_acknowledged_without_changes():
    appt = uuid.uuid4()
    outcome, keys = await process_message(*event("payment_received", appt, 1))
    assert outcome == Outcome.ACK and keys == set()


# ---------- more event scenarios ----------

async def test_no_show_and_other_cancellation_kinds_remove_the_entry():
    for kind in ("no_show", "auto_cancelled_late", "cancelled_doctor_absent", "expired"):
        appt = uuid.uuid4()
        await process_message(*booked(appt, 1, uuid.uuid4(), uuid.uuid4(), "10:00"))
        assert (await process_message(*event(kind, appt, 2)))[0] == Outcome.ACK
        assert [r[0] for r in await entries_of(appt)] == [EntryStatus.REMOVED], kind


async def test_cancellation_also_removes_the_resource_entry():
    appt, doctor, room = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, uuid.uuid4(), doctor, "10:00", resource_id=room))
    _, keys = await process_message(*event("cancelled", appt, 2))
    assert len(keys) == 2  # both queues are pushed to their screens
    assert {r[0] for r in await entries_of(appt)} == {EntryStatus.REMOVED}


async def test_check_in_marks_the_entry_without_changing_its_status():
    appt = uuid.uuid4()
    await process_message(*booked(appt, 1, uuid.uuid4(), uuid.uuid4(), "10:00"))
    await process_message(*event("checked_in", appt, 2))
    async with SessionLocal() as s:
        entry = (await s.execute(select(QueueEntry).where(QueueEntry.appointment_id == appt))).scalar_one()
    assert entry.status == EntryStatus.WAITING and entry.checked_in_at is not None


async def test_check_in_of_a_cancelled_appointment_is_ignored():
    appt = uuid.uuid4()
    await process_message(*booked(appt, 1, uuid.uuid4(), uuid.uuid4(), "10:00"))
    await process_message(*event("cancelled", appt, 2))
    await process_message(*event("checked_in", appt, 3))
    async with SessionLocal() as s:
        entry = (await s.execute(select(QueueEntry).where(QueueEntry.appointment_id == appt))).scalar_one()
    assert entry.status == EntryStatus.REMOVED and entry.checked_in_at is None


async def test_reschedule_to_another_doctor_moves_the_entry():
    appt, patient, doc_a, doc_b = (uuid.uuid4() for _ in range(4))
    await process_message(*booked(appt, 1, patient, doc_a, "10:00"))
    _, keys = await process_message(*event("rescheduled", appt, 2, patient_id=patient, doctor_id=doc_b,
                                           appointment_date=DAY, start_time="11:00"))
    assert {k.owner_id for k in keys} == {doc_a, doc_b}
    assert sorted(await entries_of(appt), key=lambda r: r[0].value) == sorted([
        (EntryStatus.REMOVED, QueueType.DOCTOR, doc_a, DAY),
        (EntryStatus.WAITING, QueueType.DOCTOR, doc_b, DAY),
    ], key=lambda r: r[0].value)


async def test_reschedule_on_the_same_day_only_changes_the_time():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    await process_message(*event("rescheduled", appt, 2, patient_id=patient, doctor_id=doctor,
                                 appointment_date=DAY, start_time="15:30", end_time="16:00"))
    async with SessionLocal() as s:
        [entry] = (await s.execute(select(QueueEntry).where(QueueEntry.appointment_id == appt))).scalars().all()
    assert str(entry.scheduled_start) == "15:30:00" and str(entry.scheduled_end) == "16:00:00"
    assert entry.status == EntryStatus.WAITING


async def test_reschedule_without_resource_leaves_the_resource_queue():
    appt, patient, doctor, room = (uuid.uuid4() for _ in range(4))
    await process_message(*booked(appt, 1, patient, doctor, "10:00", resource_id=room))
    await process_message(*event("rescheduled", appt, 2, patient_id=patient, doctor_id=doctor,
                                 appointment_date=DAY, start_time="10:00"))
    assert sorted(await entries_of(appt), key=lambda r: r[1].value) == [
        (EntryStatus.WAITING, QueueType.DOCTOR, doctor, DAY),
        (EntryStatus.REMOVED, QueueType.RESOURCE, room, DAY),
    ]


async def test_rebooking_after_cancellation_puts_the_patient_back():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    await process_message(*event("cancelled", appt, 2))
    await process_message(*event("rescheduled", appt, 3, patient_id=patient, doctor_id=doctor,
                                 appointment_date=DAY, start_time="10:00"))
    assert [r[0] for r in await entries_of(appt)] == [EntryStatus.WAITING]


async def test_stale_event_is_acknowledged_but_ignored():
    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(appt, 1, patient, doctor, "10:00"))
    await process_message(*event("completed", appt, 3))
    outcome, keys = await process_message(*event("cancelled", appt, 2))  # older than "completed"
    assert outcome == Outcome.ACK and keys == set()
    assert [r[0] for r in await entries_of(appt)] == [EntryStatus.DONE]


async def test_completed_does_not_revive_a_removed_entry():
    appt = uuid.uuid4()
    await process_message(*booked(appt, 1, uuid.uuid4(), uuid.uuid4(), "10:00"))
    await process_message(*event("cancelled", appt, 2))
    await process_message(*event("completed", appt, 3))
    assert [r[0] for r in await entries_of(appt)] == [EntryStatus.REMOVED]


async def test_event_type_is_used_when_routing_key_is_not_an_appointment_key():
    body, _ = booked(uuid.uuid4(), 1, uuid.uuid4(), uuid.uuid4(), "10:00")
    outcome, keys = await process_message(body, None)
    assert outcome == Outcome.ACK and len(keys) == 1


async def test_envelope_without_aggregate_version_is_rejected():
    import json

    body, rk = booked(uuid.uuid4(), 1, uuid.uuid4(), uuid.uuid4(), "10:00")
    data = json.loads(body)
    del data["aggregate_version"]
    assert (await process_message(json.dumps(data).encode(), rk))[0] == Outcome.REJECT


async def test_failure_rolls_back_so_the_redelivered_event_is_applied(monkeypatch):
    """The event_id is only stored if the change commits, otherwise the retry would be dropped."""
    import app.service as service

    appt, patient, doctor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    msg = booked(appt, 1, patient, doctor, "10:00", event_id=uuid.uuid4())
    real = service.get_or_create_queue

    async def boom(*a, **kw):
        raise RuntimeError("database hiccup")

    monkeypatch.setattr(service, "get_or_create_queue", boom)
    assert (await process_message(*msg))[0] == Outcome.RETRY
    async with SessionLocal() as s:
        assert (await s.execute(select(ProcessedEvent))).first() is None

    monkeypatch.setattr(service, "get_or_create_queue", real)
    assert (await process_message(*msg))[0] == Outcome.ACK
    assert len(await entries_of(appt)) == 1
