"""GET /metrics (Prometheus text format)."""
import uuid

from prometheus_client.parser import text_string_to_metric_families

from app.consumer import process_message
from tests.conftest import DAY, booked, token


async def scrape(client) -> dict[tuple[str, tuple], float]:
    r = await client.get("/metrics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    return {(s.name, tuple(sorted(s.labels.items()))): s.value
            for fam in text_string_to_metric_families(r.text) for s in fam.samples}


def value(samples, name, **labels) -> float:
    return samples.get((name, tuple(sorted(labels.items()))), 0.0)


async def test_http_requests_are_counted_by_route_template(client):
    doctor = uuid.uuid4()
    before = await scrape(client)
    for _ in range(3):
        await client.get(f"/api/v1/queues/doctors/{uuid.uuid4()}?date={DAY}", headers=token(doctor, "PATIENT"))
    await client.get(f"/api/v1/queues/doctors/{doctor}")  # no token -> 401
    after = await scrape(client)

    route = "/api/v1/queues/doctors/{doctor_id}"
    ok = dict(method="GET", route=route, status="200")
    denied = dict(method="GET", route=route, status="401")
    assert value(after, "http_requests_total", **ok) - value(before, "http_requests_total", **ok) == 3
    assert value(after, "http_requests_total", **denied) - value(before, "http_requests_total", **denied) == 1
    assert value(after, "http_request_duration_seconds_count", method="GET", route=route) >= 4
    # one label set per route, not per doctor id
    assert not any(doctor_id in str(k) for k in after for doctor_id in [str(doctor)])


async def test_event_outcomes_and_lag_are_recorded(client):
    before = await scrape(client)
    msg = booked(uuid.uuid4(), 1, uuid.uuid4(), uuid.uuid4(), "09:00", event_id=uuid.uuid4())
    await process_message(*msg)
    await process_message(*msg)
    await process_message(b"nope", "appointment.booked")
    after = await scrape(client)

    for outcome in ("ack", "duplicate", "reject"):
        diff = value(after, "queue_events_total", outcome=outcome) - value(before, "queue_events_total", outcome=outcome)
        assert diff == 1, outcome
    assert value(after, "queue_event_lag_seconds_count") - value(before, "queue_event_lag_seconds_count") == 1


async def test_call_next_results_are_counted(client):
    doctor = uuid.uuid4()
    await process_message(*booked(uuid.uuid4(), 1, uuid.uuid4(), doctor, "09:00"))
    h = token(doctor, "DOCTOR")
    queue_id = (await client.get(f"/api/v1/queues/doctors/{doctor}?date={DAY}", headers=h)).json()["queue_id"]
    before = await scrape(client)
    await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=h)
    await client.post(f"/api/v1/queues/{queue_id}/call-next", headers=h)
    after = await scrape(client)
    for result in ("called", "empty"):
        assert value(after, "queue_call_next_total", result=result) - value(before, "queue_call_next_total", result=result) == 1


async def test_version_and_broker_state_are_exposed(client):
    from app import __version__

    samples = await scrape(client)
    assert value(samples, "queue_service_info", version=__version__) == 1
    assert value(samples, "queue_broker_connected") == 0  # consumer is off in tests


def test_websocket_clients_gauge():
    from starlette.testclient import TestClient

    from app.main import app
    from app.metrics import WS_CLIENTS

    start = WS_CLIENTS._value.get()
    with TestClient(app) as tc, tc.websocket_connect(f"/api/v1/ws/queues/doctors/{uuid.uuid4()}?date={DAY}") as ws:
        ws.receive_json()
        assert WS_CLIENTS._value.get() == start + 1
    assert WS_CLIENTS._value.get() == start
