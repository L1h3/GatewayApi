import asyncio
from types import SimpleNamespace

from app.core import channel_balance_sync
from app.core.channel_balance_sync import query_upstream_balance, supports_balance_api_sync
from app.api.admin.channels import _merge_channel_extra_config, _prepare_channel_balance_response


def _channel(base_url: str, mode: str = "api_sync", account_type: str = "third_party"):
    return SimpleNamespace(
        base_url=base_url,
        balance_monitoring_mode=mode,
        balance_account_type=account_type,
    )


def test_only_explicitly_adapted_paid_channels_support_balance_api_sync():
    assert supports_balance_api_sync(_channel("https://www.dmxapi.cn/v1")) is True
    assert supports_balance_api_sync(_channel("https://api.vidu.cn")) is True
    assert supports_balance_api_sync(_channel("http://10.44.66.22:8080/v1")) is False


def test_self_hosted_channels_never_support_balance_api_sync():
    assert supports_balance_api_sync(_channel("https://www.dmxapi.cn/v1", account_type="self_hosted")) is False


def test_dmx_credential_patch_preserves_saved_values_and_only_returns_safe_status():
    channel = SimpleNamespace(
        base_url="https://www.dmxapi.cn/v1",
        balance_account_type="third_party",
        balance_monitoring_mode="api_sync",
        balance_unit="CNY",
        reported_balance_currency="CNY",
        extra_config={"dmx_system_token": "stored-secret", "dmx_user_id": "stored-user"},
    )

    assert _merge_channel_extra_config(channel, None) == channel.extra_config
    assert _merge_channel_extra_config(channel, {"dmx_user_id": "new-user"}) == {
        "dmx_system_token": "stored-secret",
        "dmx_user_id": "new-user",
    }

    response = _prepare_channel_balance_response(channel)
    assert response.dmx_balance_credentials_configured is True


def test_dmx_balance_uses_official_system_token_and_user_id_headers(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": {"quota": 1250000}}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, url, headers):
            captured["url"] = url
            captured["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(channel_balance_sync.httpx, "AsyncClient", FakeClient)
    channel = SimpleNamespace(
        base_url="https://www.dmxapi.cn/v1",
        balance_account_type="third_party",
        extra_config={"dmx_system_token": "system-token", "dmx_user_id": "dmx-user-123"},
        api_key="ordinary-api-key",
    )

    result = asyncio.run(query_upstream_balance(channel))

    assert result["status"] == "ok"
    assert result["balance"] == 2.5
    assert captured["url"] == "https://www.dmxapi.cn/api/user/self"
    assert captured["headers"]["Authorization"] == "system-token"
    assert captured["headers"]["Dmx-Api-User"] == "dmx-user-123"
    assert "Rix-Api-User" not in captured["headers"]


def test_dmx_balance_is_saved_as_cny_with_two_decimal_places(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            # 1112.466544 CNY -> 1112.47 CNY，验证不是银行家舍入。
            return {"data": {"quota": 556233272}}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr(channel_balance_sync.httpx, "AsyncClient", FakeClient)
    channel = SimpleNamespace(
        base_url="https://www.dmxapi.cn/v1",
        balance_account_type="third_party",
        extra_config={"dmx_system_token": "system-token", "dmx_user_id": "dmx-user-123"},
        api_key="ordinary-api-key",
    )

    result = asyncio.run(query_upstream_balance(channel))

    assert result["status"] == "ok"
    assert result["balance"] == 1112.47


def test_vidu_balance_uses_the_same_api_key_and_keeps_credit_unit(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "remains": [
                    {"type": "metered", "credit_remain": 3456},
                    {"type": "test", "credit_remain": 44},
                ],
                "packages": [],
            }

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def get(self, url, headers):
            captured["url"] = url
            captured["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(channel_balance_sync.httpx, "AsyncClient", FakeClient)
    channel = SimpleNamespace(
        base_url="https://api.vidu.cn",
        balance_account_type="third_party",
        api_key="vidu-api-key",
        extra_config=None,
    )

    result = asyncio.run(query_upstream_balance(channel))

    assert result == {
        "status": "ok",
        "balance": 3500.0,
        "unit": "积分",
        "breakdown": {"metered": 3456.0, "test": 44.0},
        "raw": {
            "remains": [
                {"type": "metered", "credit_remain": 3456},
                {"type": "test", "credit_remain": 44},
            ],
            "packages": [],
        },
    }
    assert captured["url"] == "https://api.vidu.cn/ent/v2/credits"
    assert captured["headers"]["Authorization"] == "Token vidu-api-key"
