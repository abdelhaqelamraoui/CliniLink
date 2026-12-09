import pytest

from app.infrastructure.workers import dispatch_outbox_worker as worker


@pytest.mark.parametrize(
    "raw_value",
    ["0", "-1", "nan", "inf", "-inf", "invalid"],
)
def test_read_poll_interval_rejects_invalid_values(raw_value):
    with pytest.raises(ValueError):
        worker._read_poll_interval(raw_value)


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("1", 1.0),
        ("2.5", 2.5),
        ("0.1", 0.1),
    ],
)
def test_read_poll_interval_accepts_positive_values(
    raw_value,
    expected,
):
    assert worker._read_poll_interval(raw_value) == expected


def test_run_outbox_job_dispatches_and_closes_publisher(monkeypatch):
    state = {"closed": False}

    class FakePublisher:
        def __init__(self, url):
            assert url == worker.RABBITMQ_URL

        def close(self):
            state["closed"] = True

    class FakeDispatcher:
        def __init__(self, publisher):
            self.publisher = publisher

        def dispatch_once(self):
            return 3

    monkeypatch.setattr(worker, "RabbitMQPublisher", FakePublisher)
    monkeypatch.setattr(worker, "OutboxDispatcher", FakeDispatcher)

    assert worker.run_outbox_job() == 3
    assert state["closed"] is True


def test_run_outbox_job_closes_publisher_after_failure(monkeypatch):
    state = {"closed": False}

    class FakePublisher:
        def __init__(self, url):
            pass

        def close(self):
            state["closed"] = True

    class FakeDispatcher:
        def __init__(self, publisher):
            pass

        def dispatch_once(self):
            raise RuntimeError("Dispatch failed")

    monkeypatch.setattr(worker, "RabbitMQPublisher", FakePublisher)
    monkeypatch.setattr(worker, "OutboxDispatcher", FakeDispatcher)

    with pytest.raises(RuntimeError, match="Dispatch failed"):
        worker.run_outbox_job()

    assert state["closed"] is True


def test_shutdown_handler_sets_shutdown_event():
    worker._shutdown_event.clear()

    worker._handle_shutdown(15, None)

    assert worker._shutdown_event.is_set()

    worker._shutdown_event.clear()
