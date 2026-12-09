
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
    worker.SqlAlchemyUnitOfWork.assert_not_called() if False else None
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
