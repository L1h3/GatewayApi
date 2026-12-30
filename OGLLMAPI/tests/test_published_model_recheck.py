from pathlib import Path
from types import SimpleNamespace

import pytest


class _FakeScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _FakeExecuteResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return _FakeScalarResult(self._rows)


class _FakeDb:
    def __init__(self, rows):
        self._rows = rows
        self.committed = False

    async def execute(self, _statement):
        return _FakeExecuteResult(self._rows)

    async def commit(self):
        self.committed = True


class _FailingChatProvider:
    async def chat_completions(self, _body):
        raise RuntimeError("upstream temporarily unavailable")


class _SuccessfulChatProvider:
    async def chat_completions(self, _body):
        return {"choices": [{"message": {"content": "hello"}}]}


def _channel(name):
    return SimpleNamespace(
        name=name,
        provider="openai",
        api_key="test-key",
        base_url="https://example.test/v1",
        is_active=True,
        status="active",
        priority=0,
        weight=1,
        consecutive_failures=0,
        models=[],
    )


def _binding(channel, priority):
    return SimpleNamespace(
        is_active=True,
        channel=channel,
        channel_model_id=None,
        upstream_model="chat-model",
        priority=priority,
        endpoint_type_resolved="chat_completions",
        protocol_profile_resolved=None,
        test_payload=None,
    )


def _video_binding(channel, priority):
    return SimpleNamespace(
        is_active=True,
        channel=channel,
        channel_model_id=None,
        upstream_model="viduq3-pro-textTovideo-720p",
        priority=priority,
        endpoint_type_resolved="responses",
        protocol_profile_resolved="responses_media",
        test_payload=None,
    )


@pytest.mark.asyncio
async def test_bulk_recheck_marks_model_ok_when_any_bound_provider_succeeds(monkeypatch):
    from app.api.admin import published_models
    import app.providers

    failing_channel = _channel("first-channel")
    ok_channel = _channel("second-channel")
    pm = SimpleNamespace(
        model_id="chat-model",
        category="chat",
        providers=[
            _binding(failing_channel, 0),
            _binding(ok_channel, 1),
        ],
        test_status=None,
        test_error=None,
        test_latency_ms=None,
        tested_at=None,
    )

    def fake_get_provider(channel, _binding):
        if channel.name == "first-channel":
            return _FailingChatProvider()
        return _SuccessfulChatProvider()

    monkeypatch.setattr(app.providers, "get_provider", fake_get_provider)

    result = await published_models._do_recheck(_FakeDb([pm]))

    assert result["ok"] == 1
    assert result["failed"] == 0
    assert pm.test_status == "ok"
    assert pm.test_error is None
    assert result["results"][0]["available"] == 1
    assert result["results"][0]["total_providers"] == 2
    assert [row["status"] for row in result["results"][0]["providers"]] == ["error", "ok"]


@pytest.mark.asyncio
async def test_bulk_recheck_safe_media_skips_exact_probe_without_marking_failed(monkeypatch):
    from app.api.admin import published_models

    channel = _channel("dmx-video")
    pm = SimpleNamespace(
        model_id="viduq3-pro-textTovideo-720p",
        category="video",
        providers=[_video_binding(channel, 0)],
        test_status=None,
        test_error=None,
        test_latency_ms=None,
        tested_at=None,
    )

    async def fail_if_called(*_args, **_kwargs):
        raise AssertionError("safe media recheck should not submit an exact media probe")

    monkeypatch.setattr(published_models, "_run_channel_model_probe", fail_if_called)

    result = await published_models._do_recheck(_FakeDb([pm]))

    assert result["ok"] == 0
    assert result["failed"] == 0
    assert result["skipped"] == 1
    assert pm.test_status == "untested"
    assert pm.test_error == "媒体模型已跳过真实探测"
    assert result["results"][0]["status"] == "untested"
    assert result["results"][0]["providers"][0]["status"] == "skipped"


def test_smart_discover_probe_does_not_use_hidden_saved_payload():
    source = Path("app/api/admin/published_models.py").read_text()
    section = source[source.index('@router.post("/smart-test")'):source.index('@router.post("/smart-test-config")')]

    assert "else cm.test_payload" not in section
    assert 'data.get("test_payload") if isinstance(data.get("test_payload"), dict) else None' in section
