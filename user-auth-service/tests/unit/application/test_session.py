from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from src.application.identity import IdentityProvider
from src.application.session import LogoutScope, inspect_refresh_token, log_out
from src.domain.errors import (
    ForbiddenOperationError,
    IdentityProviderUnavailableError,
    InvalidValueError,
)
from tests.fakes.auth import principal
from tests.fakes.identity import FakeIdentityProvider
from tests.fakes.session import FakeSessionRevoker, make_refresh_token

USER = UUID("a0000000-0000-4000-8000-000000000001")
ALLOWED = frozenset({"clinilink-web"})


async def run(
    refresh_token: str | None = None,
    *,
    all_sessions: bool = False,
    identity: FakeIdentityProvider | None = None,
    revoker: FakeSessionRevoker | None = None,
) -> LogoutScope:
    provider: IdentityProvider = identity or FakeIdentityProvider()
    return await log_out(
        principal(USER),
        refresh_token=refresh_token,
        all_sessions=all_sessions,
        identity=provider,
        revoker=revoker or FakeSessionRevoker(),
        allowed_client_ids=ALLOWED,
    )


def test_inspection_reads_the_subject_and_client() -> None:
    info = inspect_refresh_token(make_refresh_token(USER, azp="clinilink-web"))
    assert (info.subject, info.client_id) == (str(USER), "clinilink-web")


@pytest.mark.parametrize(
    "token",
    [
        "",
        "a.b",
        "a.b.c.d",
        "a.!!!.c",
        "e30.e30.sig",  # {} {} : no typ
        make_refresh_token(USER, typ="Bearer"),
        make_refresh_token(USER, typ="Offline"),
        "x." + "bnVsbA" + ".y",  # payload is JSON null
    ],
)
def test_garbage_and_non_refresh_tokens_are_rejected(token: str) -> None:
    with pytest.raises(InvalidValueError):
        inspect_refresh_token(token)


async def test_a_refresh_token_of_the_caller_is_revoked() -> None:
    revoker = FakeSessionRevoker()
    token = make_refresh_token(USER)

    scope = await run(token, revoker=revoker)

    assert scope is LogoutScope.SESSION
    assert revoker.calls == [("clinilink-web", token)]


async def test_a_token_of_somebody_else_is_forbidden_and_never_sent() -> None:
    revoker = FakeSessionRevoker()
    with pytest.raises(ForbiddenOperationError):
        await run(make_refresh_token(uuid4()), revoker=revoker)
    assert revoker.calls == []


async def test_a_token_of_an_unsupported_client_is_rejected() -> None:
    revoker = FakeSessionRevoker()
    with pytest.raises(InvalidValueError):
        await run(make_refresh_token(USER, azp="other-app"), revoker=revoker)
    assert revoker.calls == []


async def test_nothing_to_do_is_a_validation_error() -> None:
    with pytest.raises(InvalidValueError):
        await run()


async def test_all_sessions_uses_the_admin_api_and_not_the_token() -> None:
    identity, revoker = FakeIdentityProvider(), FakeSessionRevoker()
    identity.add_user(USER, "user@clinilink.test")
    identity.users[USER].sessions = 3

    scope = await run(
        make_refresh_token(uuid4()), all_sessions=True, identity=identity, revoker=revoker
    )

    assert scope is LogoutScope.ALL_SESSIONS
    assert identity.users[USER].sessions == 0
    assert revoker.calls == []


async def test_provider_failures_propagate() -> None:
    revoker = FakeSessionRevoker()
    revoker.failure = IdentityProviderUnavailableError("down")
    with pytest.raises(IdentityProviderUnavailableError):
        await run(make_refresh_token(USER), revoker=revoker)
