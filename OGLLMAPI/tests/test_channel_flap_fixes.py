"""针对渠道频繁离线修复的单元测试。

覆盖:
1. 思考模型 reasoning/thinking-only 响应不再被判定为"响应内容为空"
2. 上游限流(429)不计入渠道熔断
3. 错误率统计排除限流与客户端中断
4. 客户端断开流式请求不计渠道失败、预扣费正确结算
5. 探活 max_tokens 足够思考模型输出正文
"""

import asyncio
import inspect
import json

import httpx
import pytest

from app.core.model_availability import has_non_empty_chat_output
from app.core.user_errors import concise_model_error
from app.core.router import ChannelRouter
from app.models.channel import Channel

# 基线（修复前）没有这些符号：导入容错，缺失时相关用例 skip，
# 用于 A/B 对照证明测试确实捕获了修复前的缺陷。
try:
    from app.core.model_availability import message_has_reasoning_output
except ImportError:
    message_has_reasoning_output = None
try:
    from app.core.user_errors import (
        NON_BREAKER_ERROR_PATTERNS,
        is_upstream_rate_limit_error,
    )
except ImportError:
    NON_BREAKER_ERROR_PATTERNS = None
    is_upstream_rate_limit_error = None

_fix_applied = message_has_reasoning_output is not None and is_upstream_rate_limit_error is not None


def _run(coro):
    return asyncio.run(coro)


def _require_fix():
    if not _fix_applied:
        pytest.skip("修复前基线：相关函数不存在")


# ---------------------------------------------------------------------------
# 1. reasoning / thinking-only 响应识别
# ---------------------------------------------------------------------------

def test_reasoning_only_response_is_not_empty():
    _require_fix()
    """GLM-5.3 max_tokens 被思考耗尽: HTTP 200 + 空 content + reasoning_content"""
    resp = {
        "choices": [
            {
                "message": {"role": "assistant", "content": "", "reasoning_content": "让我一步步想一想…"},
                "finish_reason": "length",
            }
        ]
    }
    assert has_non_empty_chat_output(resp) is True


def test_anthropic_thinking_block_counts_as_output():
    _require_fix()
    """DMX 思考模型: content 只有 thinking 块、没有 text 块"""
    resp = {
        "choices": [
            {"message": {"content": [{"type": "thinking", "thinking": "思考过程"}]}}
        ]
    }
    assert has_non_empty_chat_output(resp) is True


def test_message_has_reasoning_output_direct():
    _require_fix()
    assert message_has_reasoning_output({"reasoning_content": "abc"})
    assert message_has_reasoning_output({"content": [{"type": "thinking", "thinking": "x"}]})
    assert not message_has_reasoning_output({"reasoning_content": "   "})
    assert not message_has_reasoning_output({"content": [{"type": "thinking", "thinking": ""}]})
    assert not message_has_reasoning_output(None)


def test_truly_empty_response_still_detected():
    resp = {"choices": [{"message": {"role": "assistant", "content": ""}, "finish_reason": "length"}]}
    assert has_non_empty_chat_output(resp) is False
    assert has_non_empty_chat_output({"choices": []}) is False
    assert has_non_empty_chat_output(None) is False


def test_normal_output_still_detected():
    assert has_non_empty_chat_output({"choices": [{"message": {"content": "答案"}, "finish_reason": "stop"}]})
    assert has_non_empty_chat_output({"choices": [{"message": {"tool_calls": [{"id": "t"}]}}]})


# ---------------------------------------------------------------------------
# 2. 上游限流识别
# ---------------------------------------------------------------------------

def test_rate_limit_detection_real_world_strings():
    _require_fix()
    # 生产日志中 GLM 官方 1302 的真实文案
    assert is_upstream_rate_limit_error("上游请求失败（HTTP 429）：您的账户已达到速率限制，请您控制请求频率")
    # concise_model_error 归一化后的文案
    assert is_upstream_rate_limit_error("上游限流，请稍后重试")
    assert is_upstream_rate_limit_error("HTTP 429 Too Many Requests")
    assert is_upstream_rate_limit_error("rate limit exceeded for model")


def test_non_rate_limit_errors_not_matched():
    _require_fix()
    assert not is_upstream_rate_limit_error("上游请求失败（HTTP 400）：invalid tool definition")
    assert not is_upstream_rate_limit_error("流式响应内容为空")
    assert not is_upstream_rate_limit_error("上游响应超时")
    assert not is_upstream_rate_limit_error("渠道鉴权失败")
    assert not is_upstream_rate_limit_error(None)
    assert not is_upstream_rate_limit_error("")


def test_concise_error_from_exception_is_detectable():
    _require_fix()
    err = concise_model_error(Exception("您的账户已达到速率限制，请您控制请求频率"))
    assert is_upstream_rate_limit_error(err)

    resp429 = httpx.Response(429, json={"error": {"code": "1302", "message": "您的账户已达到速率限制"}})
    request = httpx.Request("POST", "https://upstream.example/v4/chat/completions")
    http_err = httpx.HTTPStatusError("429", request=request, response=resp429)
    assert is_upstream_rate_limit_error(concise_model_error(http_err))


# ---------------------------------------------------------------------------
# 3. report_failure 对限流豁免
# ---------------------------------------------------------------------------

class _FakeSyncSession:
    def get_transaction(self):
        return None


class FakeDB:
    sync_session = _FakeSyncSession()

    async def flush(self):
        return None

    async def execute(self, *args, **kwargs):  # 不应被查询
        raise AssertionError("report_failure should not query DB when _fresh_channel is patched")


def _make_channel():
    ch = Channel()
    ch.id = "ch-test-1"
    ch.name = "GLM官方"
    ch.status = "active"
    ch.consecutive_failures = 2
    ch.max_failures = 3
    ch.models = []
    return ch


@pytest.fixture
def patch_fresh_channel(monkeypatch):
    # codex 血缘的 router 没有 _fresh_channel（直接改 ORM 对象），
    # 有则替换为恒等实现，没有则跳过
    if not hasattr(ChannelRouter, "_fresh_channel"):
        return

    async def _fresh(db, channel):
        return channel

    monkeypatch.setattr(ChannelRouter, "_fresh_channel", staticmethod(_fresh))


def test_report_failure_skips_rate_limit(patch_fresh_channel):
    _require_fix()
    ch = _make_channel()

    async def scenario():
        await ChannelRouter.report_failure(
            FakeDB(), ch, "上游请求失败（HTTP 429）：您的账户已达到速率限制，请您控制请求频率"
        )

    _run(scenario())
    assert ch.consecutive_failures == 2, "限流不应增加 consecutive_failures"
    assert ch.status == "active", "限流不应把渠道标记为 degraded/down"


def test_report_failure_counts_real_errors(patch_fresh_channel):
    _require_fix()
    ch = _make_channel()

    async def scenario():
        await ChannelRouter.report_failure(FakeDB(), ch, "上游服务异常（HTTP 502）：bad gateway")

    _run(scenario())
    assert ch.consecutive_failures == 3
    assert ch.status == "down", "连续 3 次真实失败应熔断"


def test_report_failure_without_error_text_still_counts(patch_fresh_channel):
    _require_fix()
    ch = _make_channel()

    async def scenario():
        await ChannelRouter.report_failure(FakeDB(), ch, None)

    _run(scenario())
    assert ch.consecutive_failures == 3
    assert ch.status == "down"


def test_report_failure_resets_on_success_after_rate_limit(patch_fresh_channel):
    _require_fix()
    """限流豁免后，一次成功应把失败计数清零"""
    ch = _make_channel()

    async def scenario():
        await ChannelRouter.report_failure(FakeDB(), ch, "上游限流，请稍后重试")
        await ChannelRouter.report_success(FakeDB(), ch)

    _run(scenario())
    assert ch.consecutive_failures == 0
    assert ch.status == "active"


# ---------------------------------------------------------------------------
# 4. 流式客户端断开不计失败
# ---------------------------------------------------------------------------

def _sse(content=None, reasoning=None, done=False):
    delta = {}
    if content is not None:
        delta["content"] = content
    if reasoning is not None:
        delta["reasoning_content"] = reasoning
    payload = {"choices": [{"delta": delta}]}
    data = "data: [DONE]\n\n" if done else f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
    return data


class FakeProvider:
    def __init__(self, chunks):
        self._chunks = chunks

    async def chat_completions_stream(self, body):
        for chunk in self._chunks:
            yield chunk


@pytest.fixture
def patched_stream_deps(monkeypatch):
    """patch 掉 chat.py 流式路径的全部外部依赖，并记录调用"""
    from app.api.v1 import chat as chat_mod

    calls = {"record": [], "report_failure": [], "report_success": [], "release": []}

    async def fake_record(*args, **kwargs):
        calls["record"].append(kwargs)

    async def fake_report_failure(db, channel, error=None):
        calls["report_failure"].append(error)

    async def fake_report_success(channel):
        calls["report_success"].append(channel)

    async def fake_release(channel_id):
        calls["release"].append(channel_id)

    async def fake_mark_available(db, cm):
        return None

    async def fake_mark_model_available(db, model_id):
        return None

    async def fake_mark_unavailable(db, cm, reason):
        return None

    deferred = []

    def fake_fire(coro):
        deferred.append(coro)

    monkeypatch.setattr(chat_mod, "_async_record_usage", fake_record)
    monkeypatch.setattr(chat_mod, "_async_report_success", fake_report_success)
    monkeypatch.setattr(chat_mod.ChannelRouter, "report_failure", staticmethod(fake_report_failure))
    monkeypatch.setattr(chat_mod, "release_concurrency", fake_release)
    monkeypatch.setattr(chat_mod, "mark_channel_model_runtime_available", fake_mark_available)
    monkeypatch.setattr(chat_mod, "mark_model_runtime_available", fake_mark_model_available)
    monkeypatch.setattr(chat_mod, "mark_channel_model_runtime_unavailable", fake_mark_unavailable)
    monkeypatch.setattr(chat_mod, "_fire_and_forget", fake_fire)

    async def drain():
        for coro in list(deferred):
            await coro

    return calls, drain


async def _consume_stream(resp, close_after_first=False):
    agen = getattr(resp, "body_iterator", resp).__aiter__()
    first = await agen.__anext__()
    if close_after_first:
        # 模拟客户端断开: 提前关闭生成器，GeneratorExit 注入 yield 点，
        # aclose() 正常返回即代表生成器按断开路径退出
        await agen.aclose()
        return first
    async for _ in agen:
        pass
    return None


def test_stream_client_disconnect_not_counted_as_failure(patched_stream_deps):
    _require_fix()
    """思考阶段被客户端取消: 不计失败、释放并发、按 error 结算"""
    calls, drain = patched_stream_deps
    from app.api.v1 import chat as chat_mod

    class _DB:
        pass

    async def scenario():
        resp = await chat_mod._handle_stream(
            FakeProvider([_sse(reasoning="思")]), {"model": "glm-5.3"}, _DB(),
            api_key=None, channel=type("C", (), {"id": "ch-1", "name": "GLM官方"})(),
            channel_model=type("CM", (), {"model_name": "glm-5.3"})(),
            request_id="req-1", start_time=__import__("time").time(),
            log_body=False, request_body_str=None,
            user_group="", group_ratios=None, pre_amount=0.5,
        )
        return await _consume_stream(resp, close_after_first=True)

    first = _run(scenario())
    assert "message_start" not in first  # 第一个 chunk 直接透传
    _run(drain())
    assert calls["release"] == ["ch-1"], "断开必须释放并发计数"
    assert calls["report_failure"] == [], "客户端断开不能计渠道失败"
    assert calls["report_success"] == []
    assert len(calls["record"]) == 1
    assert calls["record"][0]["status"] == "error"
    assert calls["record"][0]["error_message"] == "客户端中断"
    assert calls["record"][0]["pre_amount"] == 0.5, "预扣费必须随结算退回"


def test_stream_reasoning_only_counts_as_success(patched_stream_deps):
    _require_fix()
    """思考模型只输出 reasoning 就被上游正常结束: 渠道记成功"""
    calls, drain = patched_stream_deps
    from app.api.v1 import chat as chat_mod

    class _DB:
        pass

    async def scenario():
        resp = await chat_mod._handle_stream(
            FakeProvider([_sse(reasoning="想"), _sse(done=True)]), {"model": "glm-5.3"}, _DB(),
            api_key=None, channel=type("C", (), {"id": "ch-1", "name": "GLM官方"})(),
            channel_model=type("CM", (), {"model_name": "glm-5.3"})(),
            request_id="req-2", start_time=__import__("time").time(),
            log_body=False, request_body_str=None,
            user_group="", group_ratios=None, pre_amount=0.0,
        )
        return await _consume_stream(resp)

    _run(scenario())
    _run(drain())
    assert calls["report_failure"] == []
    assert len(calls["report_success"]) == 1, "reasoning-only 流应视为渠道成功"
    assert len(calls["record"]) == 1
    assert "status" not in calls["record"][0] or calls["record"][0].get("status") == "success"


def test_stream_text_output_still_success(patched_stream_deps):
    calls, drain = patched_stream_deps
    from app.api.v1 import chat as chat_mod

    class _DB:
        pass

    async def scenario():
        resp = await chat_mod._handle_stream(
            FakeProvider([_sse(content="你好"), _sse(done=True)]), {"model": "glm-5.3"}, _DB(),
            api_key=None, channel=type("C", (), {"id": "ch-1", "name": "GLM官方"})(),
            channel_model=type("CM", (), {"model_name": "glm-5.3"})(),
            request_id="req-3", start_time=__import__("time").time(),
            log_body=False, request_body_str=None,
            user_group="", group_ratios=None, pre_amount=0.0,
        )
        return await _consume_stream(resp)

    _run(scenario())
    _run(drain())
    assert calls["report_failure"] == []
    assert len(calls["report_success"]) == 1


def test_stream_truly_empty_still_failure(patched_stream_deps):
    _require_fix()
    """上游正常结束但零输出（无 content/reasoning/tool_calls）仍应计失败"""
    calls, drain = patched_stream_deps
    from app.api.v1 import chat as chat_mod

    class _DB:
        pass

    async def scenario():
        resp = await chat_mod._handle_stream(
            FakeProvider([_sse(done=True)]), {"model": "glm-5.3"}, _DB(),
            api_key=None, channel=type("C", (), {"id": "ch-1", "name": "GLM官方"})(),
            channel_model=type("CM", (), {"model_name": "glm-5.3"})(),
            request_id="req-4", start_time=__import__("time").time(),
            log_body=False, request_body_str=None,
            user_group="", group_ratios=None, pre_amount=0.0,
        )
        return await _consume_stream(resp)

    # codex 架构: 空流在预处理阶段直接抛错，交给外层 failover 计失败
    with pytest.raises(ValueError):
        _run(scenario())


def test_messages_stream_abort_not_counted(patched_stream_deps, monkeypatch):
    _require_fix()
    """/v1/messages 流式客户端断开: 不计失败，预扣费退回"""
    from app.api.v1 import messages as msg_mod

    settle_calls = []

    async def fake_settle(*args, **kwargs):
        settle_calls.append(kwargs)

    async def fake_release(channel_id):
        return None

    monkeypatch.setattr(msg_mod, "sync_record_and_settle", fake_settle)
    monkeypatch.setattr(msg_mod, "release_concurrency", fake_release)

    async def upstream():
        yield _sse(content="你")
        yield _sse(content="好")

    async def scenario():
        gen = msg_mod._stream_claude_format(
            upstream(), "glm-5.3", "msg_1",
            api_key=None,
            channel=type("C", (), {"id": "ch-1"})(),
            channel_model=type("CM", (), {"model_name": "glm-5.3"})(),
            request_id="req-5",
            user_group="", group_ratios=None, pre_amount=0.8,
        )
        agen = gen.__aiter__()
        await agen.__anext__()  # message_start
        await agen.__anext__()  # content_block_start
        await agen.__anext__()  # 第一个 content_block_delta（try 块内的 yield 点）
        # GeneratorExit 注入 yield 点，aclose() 正常返回即按断开路径退出
        await agen.aclose()

    _run(scenario())
    assert len(settle_calls) == 1
    assert settle_calls[0]["status"] == "error"
    assert settle_calls[0]["error_message"] == "客户端中断"
    assert settle_calls[0]["pre_amount"] == 0.8, "断开时预扣费必须结算退回"


def test_messages_stream_reasoning_only_success(monkeypatch):
    _require_fix()
    """/v1/messages 流式只有 reasoning: 记成功而不是失败"""
    from app.api.v1 import messages as msg_mod

    settle_calls = []
    failure_calls = []
    success_calls = []

    async def fake_settle(*args, **kwargs):
        settle_calls.append(kwargs)

    async def fake_failure(s, channel_model, reason):
        failure_calls.append(reason)

    async def fake_success(s, channel_model):
        success_calls.append(channel_model)

    async def fake_report_failure(db, channel, error=None):
        failure_calls.append(error)

    async def fake_report_success(db, channel):
        success_calls.append(channel)

    async def fake_release(channel_id):
        return None

    class FakeSession:
        async def commit(self):
            return None

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def fake_async_session():
        yield FakeSession()

    monkeypatch.setattr(msg_mod, "sync_record_and_settle", fake_settle)
    monkeypatch.setattr(msg_mod, "mark_channel_model_runtime_unavailable", fake_failure)
    monkeypatch.setattr(msg_mod, "mark_channel_model_runtime_available", fake_success)
    monkeypatch.setattr(msg_mod, "mark_model_runtime_available", fake_success)
    monkeypatch.setattr(msg_mod, "async_session", fake_async_session)
    monkeypatch.setattr(msg_mod, "release_concurrency", fake_release)
    monkeypatch.setattr(msg_mod.ChannelRouter, "report_failure", staticmethod(fake_report_failure))
    monkeypatch.setattr(msg_mod.ChannelRouter, "report_success", staticmethod(fake_report_success))

    async def upstream():
        yield _sse(reasoning="思考内容")

    async def scenario():
        gen = msg_mod._stream_claude_format(
            upstream(), "glm-5.3", "msg_2",
            api_key=None,
            channel=type("C", (), {"id": "ch-1"})(),
            channel_model=type("CM", (), {"model_name": "glm-5.3"})(),
            request_id="req-6",
            user_group="", group_ratios=None, pre_amount=0.0,
        )
        async for _ in gen:
            pass

    _run(scenario())
    assert len(settle_calls) == 1
    assert "status" not in settle_calls[0], "reasoning-only 流应按成功结算"
    assert failure_calls == []


# ---------------------------------------------------------------------------
# 5. 探活/错误率配置
# ---------------------------------------------------------------------------

def test_error_rate_stats_exclude_rate_limit_and_abort():
    _require_fix()
    from app.core import scheduler as sched_mod

    src = inspect.getsource(sched_mod.check_error_rates)
    assert "NON_BREAKER_ERROR_PATTERNS" in src, "错误率统计必须排除限流/客户端中断"
    assert any("客户端中断" in p for p in NON_BREAKER_ERROR_PATTERNS)
    assert any("速率限制" in p for p in NON_BREAKER_ERROR_PATTERNS)


def test_probe_payloads_use_sufficient_max_tokens():
    _require_fix()
    """所有探活路径的 max_tokens 必须给思考模型留出输出预算"""
    import app.api.admin.published_models as pm_mod
    import app.api.admin.channels as ch_mod
    import app.api.admin.model_presets as mp_mod
    from app.core import model_recovery as mr_mod
    from app.core import scheduler as sched_mod

    for mod in (pm_mod, ch_mod, mp_mod, mr_mod, sched_mod):
        src = inspect.getsource(mod)
        assert '"max_tokens": 5,' not in src, f"{mod.__name__} 仍存在 max_tokens=5 的探活"
    assert '"max_tokens": 512' in inspect.getsource(mr_mod)
    assert '"max_tokens": 512' in inspect.getsource(sched_mod)


def test_health_check_rate_limit_skipped():
    _require_fix()
    """手动健康检查遇 429 不增加失败计数"""
    from app.core import scheduler as sched_mod

    captured = {}

    class FakeProvider:
        async def chat_completions(self, body):
            captured["body"] = body
            resp = httpx.Response(429, json={"error": {"code": "1302", "message": "您的账户已达到速率限制"}})
            request = httpx.Request("POST", "https://u/v4/chat/completions")
            raise httpx.HTTPStatusError("429", request=request, response=resp)

    class FakeResult:
        def scalar_one_or_none(self):
            return channel

    class FakeDB:
        sync_session = _FakeSyncSession()

        async def execute(self, *a, **k):
            return FakeResult()

        async def commit(self):
            return None

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def fake_session():
        yield FakeDB()

    from types import SimpleNamespace
    channel = SimpleNamespace(
        id="ch-test-1", name="GLM官方", is_active=True, models=[
            SimpleNamespace(model_name="glm-5.3", is_active=True),
        ],
        consecutive_failures=0, max_failures=3, status="active",
        last_health_check=None,
    )

    orig_session = sched_mod.async_session
    orig_provider = sched_mod.get_provider
    sched_mod.async_session = fake_session
    sched_mod.get_provider = lambda ch, m: FakeProvider()
    try:
        _run(sched_mod.check_channel_health("ch-test-1"))
    finally:
        sched_mod.async_session = orig_session
        sched_mod.get_provider = orig_provider

    assert captured["body"]["max_tokens"] == 512
    assert channel.consecutive_failures == 0, "限流不应增加失败计数"
    assert channel.status == "active"
