"""What the consumer does with a RabbitMQ message for each processing outcome (no broker needed)."""
import uuid

import app.consumer as consumer_module
from app.consumer import AppointmentEventConsumer, Outcome
from app.events import Action, event_action
from tests.conftest import booked


class FakeMessage:
    def __init__(self, body: bytes, routing_key: str | None, headers: dict | None = None):
        self.body, self.routing_key, self.headers = body, routing_key, headers or {}
        self.result = None

    async def ack(self):
        self.result = "ack"

    async def nack(self, requeue: bool = True):
        self.result = f"nack(requeue={requeue})"

    async def reject(self, requeue: bool = False):
        self.result = f"reject(requeue={requeue})"


async def test_valid_event_is_acked_and_pushed(monkeypatch):
    pushed = []

    async def fake_publish(keys):
        pushed.append(keys)

    monkeypatch.setattr(consumer_module, "publish_snapshots", fake_publish)
    msg = FakeMessage(*booked(uuid.uuid4(), 1, uuid.uuid4(), uuid.uuid4(), "10:00"))
    await AppointmentEventConsumer()._handle(msg)
    assert msg.result == "ack" and len(pushed) == 1 and len(pushed[0]) == 1


async def test_duplicate_is_acked_without_push(monkeypatch):
    pushed = []

    async def fake_publish(keys):
        pushed.append(keys)

    monkeypatch.setattr(consumer_module, "publish_snapshots", fake_publish)
    body, rk = booked(uuid.uuid4(), 1, uuid.uuid4(), uuid.uuid4(), "10:00")
    c = AppointmentEventConsumer()
    await c._handle(FakeMessage(body, rk))
    second = FakeMessage(body, rk)
    await c._handle(second)
    assert second.result == "ack" and len(pushed) == 1


async def test_malformed_message_goes_to_dead_letter_queue():
    msg = FakeMessage(b"{oops", "appointment.booked")
    await AppointmentEventConsumer()._handle(msg)
    assert msg.result == "reject(requeue=False)"


async def test_processing_error_is_requeued_after_a_growing_backoff(monkeypatch):
    async def failing(body, rk):
        return Outcome.RETRY, set()

    waits = []

    async def no_wait(seconds):
        waits.append(seconds)

    monkeypatch.setattr(consumer_module, "process_message", failing)
    monkeypatch.setattr(consumer_module.asyncio, "sleep", no_wait)
    for count in (0, 1, 2, 5):
        msg = FakeMessage(b"{}", "appointment.booked", {"x-delivery-count": count})
        await AppointmentEventConsumer()._handle(msg)
        assert msg.result == "nack(requeue=True)"
    assert waits == [1, 2, 4, 10]  # capped at 10s


def test_consumer_reports_disconnected_before_start():
    assert AppointmentEventConsumer().connected is False


# ---------- routing key / event type -> action ----------

def test_event_action_mapping():
    assert event_action("appointment.booked", None) == Action.BOOK
    assert event_action("appointment.no_show", None) == Action.REMOVE
    assert event_action("appointment.checked_in", "Whatever") == Action.CHECK_IN
    # falls back to the event type when the routing key is not an appointment key
    assert event_action(None, "AppointmentAutoCancelledLate") == Action.REMOVE
    assert event_action("", "AppointmentCompleted") == Action.COMPLETE
    assert event_action("doctor.rated", "DoctorRated") is None
    assert event_action("appointment.payment_received", None) is None
    assert event_action(None, None) is None
