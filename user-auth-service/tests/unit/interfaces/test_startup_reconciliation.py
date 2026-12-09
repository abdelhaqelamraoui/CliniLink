from __future__ import annotations

from typing import cast
from unittest.mock import patch

from src.application.reconciliation import ReconciliationReport
from src.interfaces.api.dependencies import Container
from src.interfaces.api.startup import reconcile_on_startup
from tests.fakes.identity import FakeIdentityProvider


class _Container:
    def __init__(self, identity: FakeIdentityProvider | None) -> None:
        self.identity = identity
        self.uow_factory = object()


def _report(*, aborted: bool) -> ReconciliationReport:
    return ReconciliationReport(1, 0, 0, (), aborted, 0)


async def test_retries_while_keycloak_is_unavailable_then_stops() -> None:
    results = [_report(aborted=True), _report(aborted=False)]
    calls = 0

    async def fake_reconcile(*_: object, **__: object) -> ReconciliationReport:
        nonlocal calls
        calls += 1
        return results.pop(0)

    container = cast(Container, _Container(FakeIdentityProvider()))
    with patch("src.interfaces.api.startup.reconcile_identity", fake_reconcile):
        await reconcile_on_startup(container, attempts=3, retry_delay_seconds=0)
    assert calls == 2


async def test_gives_up_after_the_last_attempt() -> None:
    calls = 0

    async def fake_reconcile(*_: object, **__: object) -> ReconciliationReport:
        nonlocal calls
        calls += 1
        return _report(aborted=True)

    container = cast(Container, _Container(FakeIdentityProvider()))
    with patch("src.interfaces.api.startup.reconcile_identity", fake_reconcile):
        await reconcile_on_startup(container, attempts=3, retry_delay_seconds=0)
    assert calls == 3


async def test_an_unexpected_error_does_not_escape() -> None:
    async def fake_reconcile(*_: object, **__: object) -> ReconciliationReport:
        raise RuntimeError("database down")

    container = cast(Container, _Container(FakeIdentityProvider()))
    with patch("src.interfaces.api.startup.reconcile_identity", fake_reconcile):
        await reconcile_on_startup(container, retry_delay_seconds=0)


async def test_nothing_to_do_without_an_identity_provider() -> None:
    async def fake_reconcile(*_: object, **__: object) -> ReconciliationReport:
        raise AssertionError("must not run")

    container = cast(Container, _Container(None))
    with patch("src.interfaces.api.startup.reconcile_identity", fake_reconcile):
        await reconcile_on_startup(container)
