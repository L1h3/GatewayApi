import json
from types import SimpleNamespace

import pytest
import httpx
from fastapi import Response
from fastapi.responses import StreamingResponse
from starlette.requests import Request

from app.api.v1 import chat as chat_module
from app.api.v1.chat import _chat_stream_chunk_has_output, _prepare_chat_stream


def sse_chunk(delta=None, finish_reason=None):
    payload = {
        "choices": [
            {
                "delta": delta or {},
                "finish_reason": finish_reason,
            }
        ]
    }
    return f"data: {json.dumps(payload)}\n\n"


class DummyStreamProvider:
    def __init__(self, events):
        self.events = events

    async def chat_completions_stream(self, body):
        for event in self.events:
            if isinstance(event, Exception):
                raise event
            yield event


@pytest.mark.asyncio
async def test_prepare_chat_stream_raises_before_visible_output():
    provider = DummyStreamProvider([
        sse_chunk({"role": "assistant"}),
        RuntimeError("network error"),
    ])

    with pytest.raises(RuntimeError, match="network error"):
        await _prepare_chat_stream(provider, {"model": "demo"})


@pytest.mark.asyncio
async def test_prepare_chat_stream_buffers_until_first_output():
    role_chunk = sse_chunk({"role": "assistant"})
    content_chunk = sse_chunk({"content": "hello"})
    done_chunk = "data: [DONE]\n\n"
    provider = DummyStreamProvider([role_chunk, content_chunk, done_chunk])

    buffered, iterator = await _prepare_chat_stream(provider, {"model": "demo"})

    assert buffered == [role_chunk, content_chunk]
    remaining = []
    async for chunk in iterator:
        remaining.append(chunk)
    assert remaining == [done_chunk]


@pytest.mark.asyncio
async def test_prepare_chat_stream_rejects_empty_done_stream():
    provider = DummyStreamProvider(["data: [DONE]\n\n"])

    with pytest.raises(ValueError, match="流式响应内容为空"):
        await _prepare_chat_stream(provider, {"model": "demo"})


def test_chat_stream_chunk_has_output_accepts_reasoning_content():
    assert _chat_stream_chunk_has_output(sse_chunk({"reasoning_content": "thinking"}))


@pytest.mark.asyncio
async def test_optional_chat_param_retry_removes_deprecated_temperature():
    calls = []

    async def call(body):
        calls.append(dict(body))
        if "temperature" in body:
            request = httpx.Request("POST", "https://upstream.example/v1/chat/completions")
            response = httpx.Response(
                400,
                request=request,
                json={"error": {"message": "`temperature` is deprecated for this model."}},
            )
            raise httpx.HTTPStatusError("bad request", request=request, response=response)
        return {"choices": [{"message": {"content": "ok"}}]}

    result, effective_body, removed = await chat_module._call_with_optional_chat_param_retry(
        call,
        {"model": "claude-opus-4-7", "temperature": 0.7, "top_p": 1},
    )

    assert result["choices"][0]["message"]["content"] == "ok"
    assert removed == ("temperature",)
    assert "temperature" not in effective_body
    assert calls == [
        {"model": "claude-opus-4-7", "temperature": 0.7, "top_p": 1},
        {"model": "claude-opus-4-7", "top_p": 1},
    ]


@pytest.mark.asyncio
async def test_chat_completions_stream_fails_over_before_output(monkeypatch):
    first_channel = SimpleNamespace(id="ch-p0", name="P0", status="active")
    second_channel = SimpleNamespace(id="ch-p1", name="P1", status="active")
    first_model = SimpleNamespace(model_name="demo", upstream_model="demo-p0", channel_id="ch-p0", published_model=None)
    second_model = SimpleNamespace(model_name="demo", upstream_model="demo-p1", channel_id="ch-p1", published_model=None)
    route_calls = []
    reported_failures = []

    async def select_channel(db, model_name, excluded_channels=None):
        route_calls.append(list(excluded_channels or []))
        if not excluded_channels:
            return first_channel, first_model
        return second_channel, second_model

    async def report_failure(db, channel, error=None, **kwargs):
        reported_failures.append(channel.id)

    async def noop(*args, **kwargs):
        return None

    async def allow_rate_limit(*args, **kwargs):
        return True

    async def disable_request_body_log():
        return False

    def close_background_coro(coro):
        close = getattr(coro, "close", None)
        if close:
            close()

    monkeypatch.setattr(chat_module.ChannelRouter, "select_channel", select_channel)
    monkeypatch.setattr(chat_module.ChannelRouter, "report_failure", report_failure)
    monkeypatch.setattr(chat_module, "check_rate_limit", allow_rate_limit)
    monkeypatch.setattr(chat_module, "is_log_request_body_enabled", disable_request_body_log)
    monkeypatch.setattr(chat_module, "mark_channel_model_runtime_unavailable", noop)
    monkeypatch.setattr(chat_module, "mark_channel_model_runtime_available", noop)
    monkeypatch.setattr(chat_module, "mark_model_runtime_available", noop)
    monkeypatch.setattr(chat_module, "_fire_and_forget", close_background_coro)

    providers = {
        "ch-p0": DummyStreamProvider([
            sse_chunk({"role": "assistant"}),
            RuntimeError("network error"),
        ]),
        "ch-p1": DummyStreamProvider([
            sse_chunk({"content": "fallback ok"}),
            "data: [DONE]\n\n",
        ]),
    }
    monkeypatch.setattr(chat_module, "get_provider", lambda channel, channel_model: providers[channel.id])

    body = json.dumps({
        "model": "demo",
        "stream": True,
        "messages": [{"role": "user", "content": "hi"}],
    }).encode()

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/chat/completions",
        "headers": [(b"x-request-id", b"req-stream-failover")],
    }, receive)
    api_key = SimpleNamespace(
        id="key-test",
        allowed_models=None,
        rate_limit=0,
        org_id=None,
        user=SimpleNamespace(group="basic"),
        charge_mode="free",
    )

    response = await chat_module.chat_completions(request, Response(), api_key=api_key, db=object())

    assert isinstance(response, StreamingResponse)
    chunks = []
    async for chunk in response.body_iterator:
        chunks.append(chunk.decode() if isinstance(chunk, bytes) else chunk)

    assert route_calls == [[], ["ch-p0"]]
    assert reported_failures == ["ch-p0"]
    assert "fallback ok" in "".join(chunks)


def test_apply_contract_fixed_params_overrides_user_value():
    from app.providers.openai_provider import OpenAIProvider

    adapter = OpenAIProvider.__new__(OpenAIProvider)
    adapter.channel_model = SimpleNamespace(
        published_model=SimpleNamespace(contract_fixed_parameters={"temperature": 1})
    )
    body = {"model": "kimi-k3", "temperature": 0.7, "top_p": 0.9}

    result = adapter._apply_contract_fixed_params(body)

    assert result["temperature"] == 1
    assert result["top_p"] == 0.9
    assert body["temperature"] == 0.7  # 不污染原始请求体


def test_apply_contract_fixed_params_passthrough_without_contract():
    from app.providers.openai_provider import OpenAIProvider

    adapter = OpenAIProvider.__new__(OpenAIProvider)
    body = {"model": "gpt-4o", "temperature": 0.7}

    adapter.channel_model = SimpleNamespace(published_model=SimpleNamespace(contract_fixed_parameters=None))
    assert adapter._apply_contract_fixed_params(body) is body

    adapter.channel_model = SimpleNamespace(published_model=SimpleNamespace(contract_fixed_parameters={}))
    assert adapter._apply_contract_fixed_params(body) is body

    adapter.channel_model = SimpleNamespace(published_model=None)
    assert adapter._apply_contract_fixed_params(body) is body


def test_apply_contract_fixed_params_falls_back_to_channel_model_contract():
    from app.providers.openai_provider import OpenAIProvider

    adapter = OpenAIProvider.__new__(OpenAIProvider)
    adapter.channel_model = SimpleNamespace(
        published_model=SimpleNamespace(contract_fixed_parameters=None),
        fixed_parameters={"temperature": 1},
    )
    body = {"model": "kimi-k3", "temperature": 0.7}

    result = adapter._apply_contract_fixed_params(body)

    assert result["temperature"] == 1
    assert body["temperature"] == 0.7
