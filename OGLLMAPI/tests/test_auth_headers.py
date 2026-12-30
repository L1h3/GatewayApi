from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.core.auth import authenticate_api_key


class _Result:
    def __init__(self, api_key):
        self.api_key = api_key

    def scalar_one_or_none(self):
        return self.api_key


class _Db:
    def __init__(self, api_key):
        self.api_key = api_key
        self.execute_count = 0
        self.commit_count = 0

    async def execute(self, _stmt):
        self.execute_count += 1
        if self.execute_count == 1:
            return _Result(self.api_key)
        return _Result(None)

    async def commit(self):
        self.commit_count += 1


@pytest.mark.asyncio
async def test_authenticate_api_key_accepts_x_api_key_header():
    api_key = SimpleNamespace(
        id="k-test",
        expires_at=None,
        user=None,
        organization=None,
        quota=-1,
        used_amount=0,
        allowed_ips=None,
        user_id=None,
        org_id=None,
        charge_mode="auto",
    )
    db = _Db(api_key)
    request = Request({
        "type": "http",
        "method": "GET",
        "path": "/v1/models",
        "headers": [(b"x-api-key", b"sk-og-test")],
        "query_string": b"",
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
    })

    result = await authenticate_api_key(credentials=None, request=request, db=db)

    assert result is api_key
    assert db.execute_count == 2
    assert db.commit_count == 1
