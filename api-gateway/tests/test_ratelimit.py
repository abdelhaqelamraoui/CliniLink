import httpx

from app.ratelimit import RateLimiter
from tests.conftest import ClientFactory, TokenFactory, assert_problem


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limiter_allows_the_limit_then_refuses_until_the_window_ends() -> None:
    clock = FakeClock()
    limiter = RateLimiter(limit=3, window_seconds=60, clock=clock)
    assert [limiter.hit("ip:1").remaining for _ in range(3)] == [2, 1, 0]

    refused = limiter.hit("ip:1")
    assert not refused.allowed
    assert refused.retry_after_seconds == 60
    assert limiter.hit("ip:2").allowed  # other keys are counted apart

    clock.now += 30
    assert limiter.hit("ip:1").retry_after_seconds == 30
    clock.now += 30
    assert limiter.hit("ip:1").allowed


def test_limiter_forgets_finished_windows() -> None:
    clock = FakeClock()
    limiter = RateLimiter(limit=1, window_seconds=10, clock=clock)
    for index in range(100):
        limiter.hit(f"ip:{index}")
    clock.now += 11
    limiter.hit("ip:new")
    assert len(limiter._windows) == 1


async def test_gateway_answers_429_with_retry_after(make_client: ClientFactory) -> None:
    client = await make_client(rate_limit_requests=2, rate_limit_window_seconds=60)
    assert (await client.get("/api/v1/doctors")).status_code == 200
    assert (await client.get("/api/v1/doctors")).status_code == 200

    response = await client.get("/api/v1/doctors")
    assert_problem(response, 429, "RATE_LIMITED")
    assert 1 <= int(response.headers["retry-after"]) <= 60


async def test_authenticated_users_are_limited_by_subject(
    make_client: ClientFactory, make_token: TokenFactory
) -> None:
    client = await make_client(rate_limit_requests=1)
    alice = {"Authorization": f"Bearer {make_token(sub='alice')}"}
    bob = {"Authorization": f"Bearer {make_token(sub='bob')}"}

    assert (await client.get("/api/v1/users/me", headers=alice)).status_code == 200
    assert (await client.get("/api/v1/users/me", headers=alice)).status_code == 429
    # Same IP, but a different user: counted apart.
    assert (await client.get("/api/v1/users/me", headers=bob)).status_code == 200
    # Anonymous calls are counted per IP, apart from the users.
    assert (await client.get("/api/v1/doctors")).status_code == 200


async def test_rate_limiting_can_be_disabled(make_client: ClientFactory) -> None:
    client: httpx.AsyncClient = await make_client(rate_limit_enabled=False, rate_limit_requests=1)
    for _ in range(5):
        assert (await client.get("/api/v1/doctors")).status_code == 200
