from types import SimpleNamespace

import pytest


@pytest.mark.asyncio
async def test_get_redis_recreates_client_for_a_different_event_loop(monkeypatch):
    from app.core import rate_limiter

    clients = []

    class FakeRedis:
        def __init__(self):
            self.closed = False

        async def aclose(self):
            self.closed = True

    def fake_from_url(*_args, **_kwargs):
        client = FakeRedis()
        clients.append(client)
        return client

    monkeypatch.setattr(rate_limiter.Redis, "from_url", fake_from_url)
    rate_limiter._redis = None
    rate_limiter._redis_loop = None

    try:
        first = await rate_limiter.get_redis()
        rate_limiter._redis_loop = SimpleNamespace(name="old-loop")
        second = await rate_limiter.get_redis()
    finally:
        rate_limiter._redis = None
        rate_limiter._redis_loop = None

    assert first is clients[0]
    assert second is clients[1]
    assert first.closed is True
    assert second.closed is False
