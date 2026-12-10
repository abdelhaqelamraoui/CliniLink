
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.infrastructure.workers import expire_appointments_worker as worker


def test_run_expiration_job_executes_use_case_and_closes_session(
    monkeypatch,
):
    session = MagicMock()
    unit_of_work = MagicMock()
    use_case = MagicMock()
    use_case.execute.return_value = 3

    monkeypatch.setattr(worker, "SessionLocal", lambda: session)
    monkeypatch.setattr(
        worker,
        "SqlAlchemyUnitOfWork",
        lambda received_session: unit_of_work,
    )
    monkeypatch.setattr(
        worker,
        "ExpireAppointmentsUseCase",
        lambda received_unit_of_work: use_case,
    )

    result = worker.run_expiration_job()

    assert result == 3
    use_case.execute.assert_called_once()

    execution_time = use_case.execute.call_args.args[0]
    assert isinstance(execution_time, datetime)
    assert execution_time.tzinfo == timezone.utc

    session.close.assert_called_once()


def test_run_expiration_job_closes_session_when_use_case_fails(
    monkeypatch,
):
    session = MagicMock()
    use_case = MagicMock()
    use_case.execute.side_effect = RuntimeError("Database failure")

    monkeypatch.setattr(worker, "SessionLocal", lambda: session)
    monkeypatch.setattr(
        worker,
        "SqlAlchemyUnitOfWork",
        lambda received_session: MagicMock(),
    )
    monkeypatch.setattr(
        worker,
        "ExpireAppointmentsUseCase",
        lambda received_unit_of_work: use_case,
    )

    with pytest.raises(RuntimeError, match="Database failure"):
        worker.run_expiration_job()

    session.close.assert_called_once()


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("60", 60.0),
        ("30.5", 30.5),
        ("0.5", 0.5),
    ],
)
def test_read_expiration_interval_accepts_positive_values(
    raw_value,
    expected,
):
    assert worker._read_expiration_interval(raw_value) == expected


@pytest.mark.parametrize(
    "raw_value",
    [
        "invalid",
        "0",
        "-1",
        "nan",
        "inf",
        "-inf",
    ],
)
def test_read_expiration_interval_rejects_invalid_values(raw_value):
    with pytest.raises(ValueError):
        worker._read_expiration_interval(raw_value)


def test_main_runs_repeated_jobs_until_shutdown(monkeypatch):
    class FakeShutdownEvent:
        def __init__(self):
            self.stopped = False
            self.wait_calls = []

        def clear(self):
            self.stopped = False

        def is_set(self):
            return self.stopped

        def set(self):
            self.stopped = True

        def wait(self, timeout):
            self.wait_calls.append(timeout)
            self.stopped = True

    shutdown_event = FakeShutdownEvent()
    run_job = MagicMock(return_value=0)

    monkeypatch.setattr(worker, "_shutdown_event", shutdown_event)
    monkeypatch.setattr(worker, "run_expiration_job", run_job)
    monkeypatch.setattr(worker, "EXPIRATION_INTERVAL_SECONDS", 60.0)
    monkeypatch.setattr(worker.signal, "signal", lambda *args: None)

    worker.main()

    run_job.assert_called_once()
    assert shutdown_event.wait_calls == [60.0]


def test_main_retries_after_job_failure(monkeypatch):
    class FakeShutdownEvent:
        def __init__(self):
            self.stopped = False
            self.wait_calls = []

        def clear(self):
            self.stopped = False

        def is_set(self):
            return self.stopped

        def set(self):
            self.stopped = True

        def wait(self, timeout):
            self.wait_calls.append(timeout)
            if len(self.wait_calls) == 2:
                self.stopped = True

    shutdown_event = FakeShutdownEvent()
    run_job = MagicMock(
        side_effect=[
            RuntimeError("Temporary database failure"),
            0,
        ]
    )

    monkeypatch.setattr(worker, "_shutdown_event", shutdown_event)
    monkeypatch.setattr(worker, "run_expiration_job", run_job)
    monkeypatch.setattr(worker, "EXPIRATION_INTERVAL_SECONDS", 60.0)
    monkeypatch.setattr(worker.signal, "signal", lambda *args: None)

    worker.main()

    assert run_job.call_count == 2
    assert shutdown_event.wait_calls == [60.0, 60.0]
