import asyncio
import uuid

from app.consumer import process_message
from tests.conftest import DAY, booked, event, token


async def seed(doctor, patients_and_times):
    for patient, start in patients_and_times:
        await process_message(*booked(uuid.uuid4(), 1, patient, doctor, start))


async def test_requests_without_token_get_problem_details(client):
    r = await client.get(f"/api/v1/queues/doctors/{uuid.uuid4()}", headers={"X-Correlation-ID": "abc-123"})
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["code"] == "UNAUTHORIZED" and body["correlation_id"] == "abc-123"


async def test_patient_sees_anonymized_queue_ordered_by_time(client):
    doctor, me, other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await seed(doctor, [(other, "09:00"), (me, "09:30")])
    r = await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=token(me, "PATIENT"))
    assert r.status_code == 200
    body = r.json()
    assert body["waiting_count"] == 2
    assert [e["position"] for e in body["waiting"]] == [1, 2]
    assert [e["is_mine"] for e in body["waiting"]] == [False, True]
    assert all("patient_id" not in e for e in body["waiting"])


async def test_doctor_sees_patient_ids_in_own_queue(client):
    doctor, patient = uuid.uuid4(), uuid.uuid4()
    await seed(doctor, [(patient, "09:00")])
    r = await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=token(doctor, "DOCTOR"))
    assert r.json()["waiting"][0]["patient_id"] == str(patient)


async def test_empty_day_returns_empty_queue(client):
    r = await client.get(f"/api/v1/queues/doctors/{uuid.uuid4()}?date={DAY}", headers=token(uuid.uuid4(), "PATIENT"))
    assert r.status_code == 200 and r.json()["queue_id"] is None and r.json()["waiting"] == []


async def test_call_next_flow_and_permissions(client):
    doctor, p1, p2 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await seed(doctor, [(p2, "10:00"), (p1, "09:00")])
    queue_id = (await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=token(doctor, "DOCTOR"))).json()["queue_id"]

    # a patient or another doctor cannot call patients
    assert (await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=token(p1, "PATIENT"))).status_code == 403
    assert (await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=token(uuid.uuid4(), "DOCTOR"))).status_code == 403

    r = await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=token(doctor, "DOCTOR"))
    assert r.status_code == 200
    assert r.json()["called"]["patient_id"] == str(p1)  # earliest appointment first
    assert r.json()["queue"]["waiting_count"] == 1

    staff = token(uuid.uuid4(), "STAFF")
    assert (await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=staff)).json()["called"]["patient_id"] == str(p2)
    r = await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=staff)
    assert r.status_code == 409 and r.json()["code"] == "QUEUE_EMPTY"


async def test_concurrent_call_next_never_calls_the_same_patient_twice(client):
    doctor = uuid.uuid4()
    await seed(doctor, [(uuid.uuid4(), f"09:{m:02d}") for m in range(0, 50, 10)])  # 5 patients
    queue_id = (await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=token(doctor, "DOCTOR"))).json()["queue_id"]
    staff = token(uuid.uuid4(), "STAFF")
    results = await asyncio.gather(*(client.post(f"/api/v1/queues/{queue_id}/call-next", headers=staff) for _ in range(8)))
    called = [r.json()["called"]["entry_id"] for r in results if r.status_code == 200]
    assert len(called) == 5 and len(set(called)) == 5
    assert sorted(r.status_code for r in results).count(409) == 3


async def test_status_transitions(client):
    doctor = uuid.uuid4()
    await seed(doctor, [(uuid.uuid4(), "09:00")])
    q = (await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=token(doctor, "DOCTOR"))).json()
    url = f"/api/v1/queues/{q['queue_id']}/entries/{q['waiting'][0]['entry_id']}"
    h = token(doctor, "DOCTOR")

    r = await client.patch(url, json={"status": "DONE"}, headers=h)  # WAITING -> DONE not allowed
    assert r.status_code == 409 and r.json()["code"] == "INVALID_TRANSITION"
    for status in ("CALLED", "IN_CONSULTATION"):
        assert (await client.patch(url, json={"status": status}, headers=h)).status_code == 200
    r = await client.patch(url, json={"status": "DONE"}, headers=h)
    assert r.status_code == 200 and r.json()["current"] == [] and r.json()["waiting"] == []
    assert (await client.patch(url, json={"status": "BOGUS"}, headers=h)).status_code == 400


async def test_my_entries_gives_position(client):
    from app.service import today

    doctor, me = uuid.uuid4(), uuid.uuid4()
    day = str(today())
    for patient, start in [(uuid.uuid4(), "08:00"), (uuid.uuid4(), "08:30"), (me, "09:00")]:
        await process_message(*booked(uuid.uuid4(), 1, patient, doctor, start, day=day))
    r = await client.get("/api/v1/queues/me", headers=token(me, "PATIENT"))
    assert r.status_code == 200
    [mine] = r.json()
    assert mine["doctor_id"] == str(doctor) and mine["entry"]["position"] == 3


def test_websocket_pushes_updates():
    from starlette.testclient import TestClient

    from app.main import app

    doctor, patient = uuid.uuid4(), uuid.uuid4()
    with TestClient(app) as tc, tc.websocket_connect(f"/api/v1/ws/queues/doctors/{doctor}?date={DAY}") as ws:
        assert ws.receive_json()["waiting_count"] == 0
        tc.portal.call(process_and_publish, booked(uuid.uuid4(), 1, patient, doctor, "09:00"))
        update = ws.receive_json()
        assert update["waiting_count"] == 1 and "patient_id" not in update["waiting"][0]


async def process_and_publish(msg):
    from app.realtime import publish_snapshots

    _, keys = await process_message(*msg)
    await publish_snapshots(keys)


async def test_health(client):
    from app import __version__

    assert (await client.get("/health/live")).json() == {"status": "UP", "version": __version__}
    r = await client.get("/health/ready")
    assert r.status_code == 200 and r.json()["checks"]["database"] == "UP"


# ---------- more API behaviour ----------

async def queue_of(client, doctor):
    return (await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=token(doctor, "DOCTOR"))).json()


async def test_resource_queue_is_anonymized_for_patients_and_full_for_staff(client):
    room, doctor, patient = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await process_message(*booked(uuid.uuid4(), 1, patient, doctor, "09:00", resource_id=room))
    url = f"/api/v1/queues/resources/{room}?date={DAY}"

    as_patient = (await client.get(url, headers=token(patient, "PATIENT"))).json()
    assert as_patient["type"] == "RESOURCE" and as_patient["resource_id"] == str(room)
    assert as_patient["doctor_id"] is None
    assert "patient_id" not in as_patient["waiting"][0] and as_patient["waiting"][0]["is_mine"] is True

    as_staff = (await client.get(url, headers=token(uuid.uuid4(), "ADMIN"))).json()
    assert as_staff["waiting"][0]["patient_id"] == str(patient)
    # a doctor does not manage resource queues, even when their patient is in it
    as_doctor = (await client.get(url, headers=token(doctor, "DOCTOR"))).json()
    assert "patient_id" not in as_doctor["waiting"][0]


async def test_other_doctor_sees_anonymized_queue(client):
    doctor, patient = uuid.uuid4(), uuid.uuid4()
    await seed(doctor, [(patient, "09:00")])
    body = (await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}",
                             headers=token(uuid.uuid4(), "DOCTOR"))).json()
    assert "patient_id" not in body["waiting"][0] and "appointment_id" not in body["waiting"][0]


async def test_estimated_time_uses_the_service_timezone(client):
    doctor = uuid.uuid4()
    await seed(doctor, [(uuid.uuid4(), "09:00")])
    body = await queue_of(client, doctor)
    assert body["waiting"][0]["estimated_time"] == f"{DAY}T09:00:00+01:00"  # Europe/Paris in November


async def test_called_patient_is_shown_as_current_with_position_zero(client):
    doctor, p1, p2 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await seed(doctor, [(p1, "09:00"), (p2, "09:30")])
    q = await queue_of(client, doctor)
    r = await client.post(f"/api/v1/queues/{q['queue_id']}/call-next", headers=token(doctor, "DOCTOR"))
    body = r.json()["queue"]
    assert [(e["patient_id"], e["position"], e["status"]) for e in body["current"]] == [(str(p1), 0, "CALLED")]
    assert [(e["patient_id"], e["position"]) for e in body["waiting"]] == [(str(p2), 1)]


async def test_called_patient_can_be_sent_back_to_waiting_or_removed(client):
    doctor = uuid.uuid4()
    await seed(doctor, [(uuid.uuid4(), "09:00"), (uuid.uuid4(), "09:30")])
    q = await queue_of(client, doctor)
    h = token(uuid.uuid4(), "STAFF")
    first, second = (e["entry_id"] for e in q["waiting"])
    base = f"/api/v1/queues/{q['queue_id']}/entries"

    await client.post(f"/api/v1/queues/{q['queue_id']}/call-next", headers=h)
    r = await client.patch(f"{base}/{first}", json={"status": "WAITING"}, headers=h)  # not there yet
    assert r.status_code == 200 and [e["entry_id"] for e in r.json()["waiting"]] == [first, second]

    r = await client.patch(f"{base}/{second}", json={"status": "REMOVED"}, headers=h)
    assert r.status_code == 200 and r.json()["waiting_count"] == 1
    r = await client.patch(f"{base}/{second}", json={"status": "WAITING"}, headers=h)  # REMOVED is final
    assert r.status_code == 409 and r.json()["code"] == "INVALID_TRANSITION"


async def test_in_consultation_cannot_go_back_to_waiting(client):
    doctor = uuid.uuid4()
    await seed(doctor, [(uuid.uuid4(), "09:00")])
    q = await queue_of(client, doctor)
    url = f"/api/v1/queues/{q['queue_id']}/entries/{q['waiting'][0]['entry_id']}"
    h = token(doctor, "DOCTOR")
    for status in ("CALLED", "IN_CONSULTATION"):
        await client.patch(url, json={"status": status}, headers=h)
    assert (await client.patch(url, json={"status": "WAITING"}, headers=h)).status_code == 409


async def test_patient_cannot_change_entries(client):
    doctor, patient = uuid.uuid4(), uuid.uuid4()
    await seed(doctor, [(patient, "09:00")])
    q = await queue_of(client, doctor)
    r = await client.patch(f"/api/v1/queues/{q['queue_id']}/entries/{q['waiting'][0]['entry_id']}",
                           json={"status": "REMOVED"}, headers=token(patient, "PATIENT"))
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"


async def test_unknown_queue_and_entry_return_404(client):
    staff = token(uuid.uuid4(), "STAFF")
    r = await client.post(f"/api/v1/queues/{uuid.uuid4()}/call-next", headers=staff)
    assert r.status_code == 404 and r.json()["code"] == "QUEUE_NOT_FOUND"

    doctor = uuid.uuid4()
    await seed(doctor, [(uuid.uuid4(), "09:00")])
    q = await queue_of(client, doctor)
    r = await client.patch(f"/api/v1/queues/{q['queue_id']}/entries/{uuid.uuid4()}",
                           json={"status": "CALLED"}, headers=staff)
    assert r.status_code == 404 and r.json()["code"] == "ENTRY_NOT_FOUND"


async def test_entry_of_another_queue_is_not_found(client):
    doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
    await seed(doc_a, [(uuid.uuid4(), "09:00")])
    await seed(doc_b, [(uuid.uuid4(), "09:00")])
    qa, qb = await queue_of(client, doc_a), await queue_of(client, doc_b)
    r = await client.patch(f"/api/v1/queues/{qa['queue_id']}/entries/{qb['waiting'][0]['entry_id']}",
                           json={"status": "CALLED"}, headers=token(uuid.uuid4(), "STAFF"))
    assert r.status_code == 404


async def test_invalid_parameters_give_validation_problem(client):
    h = token(uuid.uuid4(), "PATIENT")
    r = await client.get("/api/v1/queues/doctors/not-a-uuid", headers=h)
    assert r.status_code == 400 and r.json()["code"] == "VALIDATION_FAILED"
    r = await client.get(f"/api/v1/queues/doctors/{uuid.uuid4()}?date=2026-13-45", headers=h)
    assert r.status_code == 400 and r.json()["code"] == "VALIDATION_FAILED"


async def test_correlation_id_is_generated_when_missing(client):
    r = await client.get("/health/live")
    assert len(r.headers["X-Correlation-ID"]) == 36  # a UUID
    r = await client.get("/health/live", headers={"X-Correlation-ID": "trace-1"})
    assert r.headers["X-Correlation-ID"] == "trace-1"


async def test_my_entries_skips_past_days_and_finished_entries(client):
    from datetime import timedelta

    from app.service import today

    doctor, me = uuid.uuid4(), uuid.uuid4()
    yesterday, tomorrow = str(today() - timedelta(days=1)), str(today() + timedelta(days=1))
    await process_message(*booked(uuid.uuid4(), 1, me, doctor, "09:00", day=yesterday))
    cancelled = uuid.uuid4()
    await process_message(*booked(cancelled, 1, me, doctor, "10:00", day=tomorrow))
    await process_message(*event("cancelled", cancelled, 2))
    await process_message(*booked(uuid.uuid4(), 1, me, doctor, "11:00", day=tomorrow))

    body = (await client.get("/api/v1/queues/me", headers=token(me, "PATIENT"))).json()
    assert [(m["date"], m["entry"]["scheduled_start"]) for m in body] == [(tomorrow, "11:00:00")]


async def test_my_entries_is_empty_for_someone_with_no_booking(client):
    r = await client.get("/api/v1/queues/me", headers=token(uuid.uuid4(), "PATIENT"))
    assert r.status_code == 200 and r.json() == []


async def test_readiness_is_degraded_when_broker_is_down(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "consumer_enabled", True)  # consumer is not running in tests
    r = await client.get("/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "DEGRADED",
                        "checks": {"database": "UP", "broker": "DOWN", "realtime": "LOCAL"}}


async def test_openapi_is_served_under_the_gateway_prefix(client):
    r = await client.get("/api/v1/queues/openapi.json")
    assert r.status_code == 200 and "/api/v1/queues/{queue_id}/call-next" in r.json()["paths"]
