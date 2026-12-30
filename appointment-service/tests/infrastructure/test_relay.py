import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from aio_pika.exceptions import PublishError

from app.infrastructure.messaging.relay import BATCH, NO_QUEUE, publish_pending
from app.infrastructure.persistence.appointment_model import OutboxModel

START = datetime(2030, 1, 7, tzinfo=UTC)


def add_event(db, routing_key: str, position: int = 0) -> UUID:
    event_id = uuid4()
    with db() as s:
        s.add(
            OutboxModel(
                event_id=event_id,
                routing_key=routing_key,
                envelope={"event_id": str(event_id), "event_type": "X"},
                created_at=START + timedelta(seconds=position),
            )
        )
        s.commit()
    return event_id


def stored(db, event_id: UUID) -> OutboxModel:
    with db() as s:
        return s.get(OutboxModel, event_id)


class Returned(PublishError):
    def __init__(self) -> None:
        Exception.__init__(self, "returned")


class Exchange:
    """No queue is bound to "unbound"; every publish fails while ``down``."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.down = False

    async def publish(self, message, routing_key, mandatory):
        assert mandatory
        if self.down:
            raise ConnectionError("broker down")
        if routing_key == "unbound":
            raise Returned
        self.sent.append(message.message_id)


def test_a_returned_event_is_kept_and_does_not_stop_the_others(db):
    lost = add_event(db, "unbound", 0)
    sent = add_event(db, "appointment.booked", 1)
    exchange = Exchange()
    assert asyncio.run(publish_pending(exchange)) == 1
    assert exchange.sent == [str(sent)]
    row = stored(db, lost)
    assert (row.published_at, row.last_error, row.attempts) == (None, NO_QUEUE, 1)


def test_a_full_batch_of_returned_events_does_not_hide_newer_ones(db):
    for n in range(BATCH):
        add_event(db, "unbound", n)
    sent = add_event(db, "appointment.booked", BATCH)
    exchange = Exchange()
    assert asyncio.run(publish_pending(exchange)) == 1
    assert exchange.sent == [str(sent)]


def test_events_wait_in_order_while_the_broker_is_down(db):
    ids = [str(add_event(db, "appointment.booked", n)) for n in range(3)]
    exchange = Exchange()
    exchange.down = True
    for _ in range(5):
        assert asyncio.run(publish_pending(exchange)) == 0
    exchange.down = False
    assert asyncio.run(publish_pending(exchange)) == 3
    assert exchange.sent == ids
