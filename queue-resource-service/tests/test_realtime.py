"""Broadcaster without Redis, and its fallback when Redis is unreachable."""
from app.realtime import Broadcaster


class FakeSocket:
    def __init__(self, broken: bool = False):
        self.sent, self.broken = [], broken

    async def send_json(self, data):
        if self.broken:
            raise RuntimeError("client went away")
        self.sent.append(data)


async def test_local_delivery_only_to_subscribers_of_that_queue():
    b = Broadcaster(None)
    a1, a2, other = FakeSocket(), FakeSocket(), FakeSocket()
    b.subscribe("DOCTOR:a:2026-11-10", a1)
    b.subscribe("DOCTOR:a:2026-11-10", a2)
    b.subscribe("DOCTOR:b:2026-11-10", other)
    await b.publish("DOCTOR:a:2026-11-10", {"n": 1})
    assert a1.sent == a2.sent == [{"n": 1}] and other.sent == []
    assert await b.status() == "LOCAL"


async def test_broken_socket_is_dropped():
    b = Broadcaster(None)
    good, broken = FakeSocket(), FakeSocket(broken=True)
    b.subscribe("k", good)
    b.subscribe("k", broken)
    await b.publish("k", {"n": 1})
    await b.publish("k", {"n": 2})
    assert good.sent == [{"n": 1}, {"n": 2}]
    assert b._subscribers["k"] == {good}


async def test_unsubscribing_last_client_forgets_the_queue():
    b = Broadcaster(None)
    ws = FakeSocket()
    b.subscribe("k", ws)
    b.unsubscribe("k", ws)
    assert "k" not in b._subscribers


async def test_redis_down_falls_back_to_local_delivery_and_reports_down():
    b = Broadcaster("redis://127.0.0.1:1/0")  # nothing listens there
    await b.start()
    try:
        ws = FakeSocket()
        b.subscribe("k", ws)
        await b.publish("k", {"n": 1})
        assert ws.sent == [{"n": 1}]
        assert await b.status() == "DOWN"
    finally:
        await b.stop()
