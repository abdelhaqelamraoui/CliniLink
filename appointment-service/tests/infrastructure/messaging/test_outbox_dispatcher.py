
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.application.dto.outbox_event import OutboxEvent
from app.infrastructure.messaging import outbox_dispatcher as dispatcher


@pytest.fixture
def event():
    return OutboxEvent(
        event_id=uuid4(),
        event_type="AppointmentBooked",
        event_version=1,
        aggregate_id=uuid4(),
        aggregate_version=1,
        occurred_at=datetime.now(timezone.utc),
        correlation_id="correlation-123",
        producer="appointment-service",
        payload={"patient_id": "patient-1"},
    )


@pytest.fixture
def repository_state(event):
    return {
        "events": {event.event_id: event},
        "attempts": {event.event_id: 0},
        "published": set(),
        "dead_lettered": set(),
    }


@pytest.fixture
def setup_dispatcher(monkeypatch, repository_state):
    class FakeSession:
        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    class FakeRepository:
        def __init__(self, session):
            self.state = repository_state

        def get_pending(self, limit=50):
            pending = [
                event
                for event_id, event in self.state["events"].items()
                if event_id not in self.state["published"]
                and event_id not in self.state["dead_lettered"]
            ]
            return pending[:limit]

        def get_attempts(self, event_id):
            return self.state["attempts"][event_id]

        def record_failure(self, event_id, error):
            self.state["attempts"][event_id] += 1
            return self.state["attempts"][event_id]

        def mark_published(self, event_id):
            self.state["published"].add(event_id)

        def mark_dead_lettered(self, event_id):
            self.state["dead_lettered"].add(event_id)

    monkeypatch.setattr(
        dispatcher,
        "SessionLocal",
        lambda: FakeSession(),
    )
    monkeypatch.setattr(
        dispatcher,
        "SqlAlchemyOutboxRepository",
        FakeRepository,
    )

    return repository_state


def test_successful_publication_marks_event_as_published(
    event,
    setup_dispatcher,
):
    from unittest.mock import MagicMock

    publisher = MagicMock()
    service = dispatcher.OutboxDispatcher(publisher)

    result = service.dispatch_once()

    assert result == 1
    publisher.publish.assert_called_once_with(event)
    publisher.publish_dead_letter.assert_not_called()
    assert event.event_id in setup_dispatcher["published"]
    assert setup_dispatcher["attempts"][event.event_id] == 0


@pytest.mark.parametrize("failure_count", [1, 2])
def test_publication_failures_do_not_dead_letter_before_limit(
    event,
    setup_dispatcher,
    failure_count,
):
    from unittest.mock import MagicMock

    publisher = MagicMock()
    publisher.publish.side_effect = RuntimeError("Broker unavailable")

    service = dispatcher.OutboxDispatcher(
        publisher,
        max_attempts=3,
    )

    for _ in range(failure_count):
        assert service.dispatch_once() == 0

    assert publisher.publish.call_count == failure_count
    publisher.publish_dead_letter.assert_not_called()
    assert setup_dispatcher["attempts"][event.event_id] == failure_count
    assert event.event_id not in setup_dispatcher["dead_lettered"]


def test_third_failure_publishes_to_dead_letter_exchange(
    event,
    setup_dispatcher,
):
    from unittest.mock import MagicMock

    publisher = MagicMock()
    publisher.publish.side_effect = RuntimeError("Broker unavailable")

    service = dispatcher.OutboxDispatcher(
        publisher,
        max_attempts=3,
    )

    for _ in range(3):
        service.dispatch_once()

    assert publisher.publish.call_count == 3
    publisher.publish_dead_letter.assert_called_once_with(
        event,
        3,
        "Broker unavailable",
    )
    assert event.event_id in setup_dispatcher["dead_lettered"]


def test_failed_dead_letter_publication_is_retried_without_main_publish(
    event,
    setup_dispatcher,
):
    from unittest.mock import MagicMock

    publisher = MagicMock()
    publisher.publish.side_effect = RuntimeError("Broker unavailable")
    publisher.publish_dead_letter.side_effect = [
        RuntimeError("DLX unavailable"),
        None,
    ]

    service = dispatcher.OutboxDispatcher(
        publisher,
        max_attempts=3,
    )

    for _ in range(3):
        service.dispatch_once()

    assert event.event_id not in setup_dispatcher["dead_lettered"]

    service.dispatch_once()

    assert publisher.publish.call_count == 3
    assert publisher.publish_dead_letter.call_count == 2
    assert event.event_id in setup_dispatcher["dead_lettered"]


def test_dead_lettered_event_is_not_published_again(
    event,
    setup_dispatcher,
):
    from unittest.mock import MagicMock

    publisher = MagicMock()
    publisher.publish.side_effect = RuntimeError("Broker unavailable")

    service = dispatcher.OutboxDispatcher(
        publisher,
        max_attempts=1,
    )

    service.dispatch_once()

    assert event.event_id in setup_dispatcher["dead_lettered"]

    service.dispatch_once()

    assert publisher.publish.call_count == 1
    assert publisher.publish_dead_letter.call_count == 1
