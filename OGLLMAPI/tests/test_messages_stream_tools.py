"""Anthropic /v1/messages 兼容性回归测试。

重点覆盖 Claude Code 依赖的流式工具调用语义：
- OpenAI ``tool_calls`` 必须转换成 Anthropic ``tool_use`` 内容块；
- ``finish_reason`` 必须映射为正确的 ``stop_reason``；
- 纯工具调用的响应不能被判定为空响应；
- 上游流中错误必须以 ``event: error`` 暴露，而不是伪装成正常结束。
"""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.api.v1 import messages as msg_mod
from app.api.v1.messages import (
    _claude_to_openai,
    _estimate_anthropic_input_tokens,
    _openai_to_claude,
    _stream_claude_format,
    _stream_native_claude,
)
from app.providers.anthropic_provider import AnthropicProvider


def _chunk(delta=None, finish=None, usage=None) -> str:
    payload = {
        "id": "chatcmpl-test",
        "object": "chat.completion.chunk",
        "model": "glm-5.3",
        "choices": [{"index": 0, "delta": delta or {}, "finish_reason": finish}],
    }
    if usage is not None:
        payload["usage"] = usage
    return f"data: {json.dumps(payload)}\n\n"


def _parse_sse(raw_chunks):
    """返回 [(event_type, payload), ...]"""
    events = []
    for raw in raw_chunks:
        for frame in raw.strip().split("\n\n"):
            if not frame.strip():
                continue
            event_type = None
            payload = None
            for line in frame.split("\n"):
                if line.startswith("event: "):
                    event_type = line[7:]
                elif line.startswith("data: "):
                    payload = json.loads(line[6:])
            events.append((event_type, payload))
    return events


class _FakeSession:
    async def commit(self):
        return None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


def _patch_stream_deps(monkeypatch):
    calls = {"settle": [], "success": [], "failure": [], "released": []}

    async def fake_settle(*args, **kwargs):
        calls["settle"].append({"args": args, "kwargs": kwargs})

    async def fake_release(channel_id):
        calls["released"].append(channel_id)

    async def fake_available(session, channel_model):
        calls["success"].append(channel_model)

    async def fake_unavailable(session, channel_model, reason):
        calls["failure"].append(reason)

    async def fake_report_success(session, channel):
        calls["success"].append(channel)

    async def fake_report_failure(session, channel, error=None, **kwargs):
        calls["failure"].append(error)

    monkeypatch.setattr(msg_mod, "sync_record_and_settle", fake_settle)
    monkeypatch.setattr(msg_mod, "release_concurrency", fake_release)
    monkeypatch.setattr(msg_mod, "async_session", lambda: _FakeSession())
    monkeypatch.setattr(msg_mod, "mark_channel_model_runtime_available", fake_available)
    monkeypatch.setattr(msg_mod, "mark_channel_model_runtime_unavailable", fake_unavailable)
    monkeypatch.setattr(msg_mod, "mark_model_runtime_available", fake_available)
    monkeypatch.setattr(msg_mod.ChannelRouter, "report_success", staticmethod(fake_report_success))
    monkeypatch.setattr(msg_mod.ChannelRouter, "report_failure", staticmethod(fake_report_failure))
    return calls


async def _collect(gen):
    return [item async for item in gen]


def _run_stream(monkeypatch, upstream_factory, **kwargs):
    calls = _patch_stream_deps(monkeypatch)

    async def scenario():
        gen = _stream_claude_format(
            upstream_factory(),
            "glm-5.3",
            "msg_test",
            api_key=None,
            channel=SimpleNamespace(id="ch-1", name="test-channel", provider="openai"),
            channel_model=SimpleNamespace(model_name="glm-5.3"),
            request_id="req-test",
            user_group="",
            group_ratios=None,
            pre_amount=0.0,
            **kwargs,
        )
        return await _collect(gen)

    chunks = asyncio.run(scenario())
    return chunks, calls


def test_stream_converts_text_and_tool_calls_to_anthropic_blocks(monkeypatch):
    async def upstream():
        yield _chunk({"content": "Let me inspect the file."})
        yield _chunk({"tool_calls": [{
            "index": 0, "id": "call_abc", "type": "function",
            "function": {"name": "Read", "arguments": ""},
        }]})
        yield _chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"file_path":'}}]})
        yield _chunk({"tool_calls": [{"index": 0, "function": {"arguments": '"/tmp/a.py"}'}}]})
        yield _chunk({}, finish="tool_calls", usage={"prompt_tokens": 1234, "completion_tokens": 56})
        yield "data: [DONE]\n\n"

    chunks, calls = _run_stream(monkeypatch, upstream)
    events = _parse_sse(chunks)

    text_starts = [p for t, p in events if t == "content_block_start" and p["content_block"]["type"] == "text"]
    tool_starts = [p for t, p in events if t == "content_block_start" and p["content_block"]["type"] == "tool_use"]
    tool_deltas = [p for t, p in events if t == "content_block_delta" and p["delta"]["type"] == "input_json_delta"]
    message_delta = [p for t, p in events if t == "message_delta"][0]

    assert len(text_starts) == 1 and text_starts[0]["index"] == 0
    assert len(tool_starts) == 1
    assert tool_starts[0]["index"] == 1
    assert tool_starts[0]["content_block"]["id"] == "call_abc"
    assert tool_starts[0]["content_block"]["name"] == "Read"
    assert tool_deltas[0]["index"] == 1
    assert json.loads(tool_deltas[0]["delta"]["partial_json"]) == {"file_path": "/tmp/a.py"}
    assert message_delta["delta"]["stop_reason"] == "tool_use"
    assert events[-1][0] == "message_stop"
    # 正常工具流必须按成功结算，且释放并发计数
    assert calls["settle"][0]["kwargs"].get("status") is None
    assert calls["released"] == ["ch-1"]


def test_stream_tool_only_turn_is_not_treated_as_empty(monkeypatch):
    async def upstream():
        yield _chunk({"tool_calls": [{
            "index": 0, "id": "call_1", "type": "function",
            "function": {"name": "Bash", "arguments": '{"command":"ls"}'},
        }]})
        yield _chunk({}, finish="tool_calls")
        yield "data: [DONE]\n\n"

    chunks, calls = _run_stream(monkeypatch, upstream)
    events = _parse_sse(chunks)

    assert [p for t, p in events if t == "content_block_start" and p["content_block"]["type"] == "tool_use"]
    assert events[-2][1]["delta"]["stop_reason"] == "tool_use"
    assert calls["settle"][0]["kwargs"].get("status") is None, "工具调用是有效输出，不能按空响应报错"


def test_stream_emits_parallel_tool_calls_with_sequential_indices(monkeypatch):
    async def upstream():
        yield _chunk({"tool_calls": [
            {"index": 0, "id": "call_a", "type": "function", "function": {"name": "Read", "arguments": '{"file_path":"/a"}'}},
            {"index": 1, "id": "call_b", "type": "function", "function": {"name": "Bash", "arguments": '{"command":"ls"}'}},
        ]})
        yield _chunk({}, finish="tool_calls")

    chunks, _ = _run_stream(monkeypatch, upstream)
    events = _parse_sse(chunks)
    starts = [p for t, p in events if t == "content_block_start" and p["content_block"]["type"] == "tool_use"]

    assert [s["index"] for s in starts] == [0, 1]
    assert [s["content_block"]["id"] for s in starts] == ["call_a", "call_b"]
    assert [p for t, p in events if t == "message_delta"][0]["delta"]["stop_reason"] == "tool_use"


def test_stream_appends_argument_fragments_without_index(monkeypatch):
    """部分上游只在首个分片带 index，后续 arguments 分片不带 index。"""

    async def upstream():
        yield _chunk({"tool_calls": [{
            "index": 0, "id": "call_1", "type": "function",
            "function": {"name": "Bash", "arguments": '{"command":'},
        }]})
        yield _chunk({"tool_calls": [{"function": {"arguments": '"ls -la"}'}}]})
        yield _chunk({}, finish="tool_calls")

    chunks, _ = _run_stream(monkeypatch, upstream)
    tool_deltas = [
        p for t, p in _parse_sse(chunks)
        if t == "content_block_delta" and p["delta"]["type"] == "input_json_delta"
    ]

    assert json.loads(tool_deltas[0]["delta"]["partial_json"]) == {"command": "ls -la"}


def test_stream_maps_length_finish_reason_to_max_tokens(monkeypatch):
    async def upstream():
        yield _chunk({"content": "partial"})
        yield _chunk({}, finish="length")
        yield "data: [DONE]\n\n"

    chunks, _ = _run_stream(monkeypatch, upstream)
    message_delta = [p for t, p in _parse_sse(chunks) if t == "message_delta"][0]
    assert message_delta["delta"]["stop_reason"] == "max_tokens"


def test_stream_emits_error_event_when_upstream_errors_mid_stream(monkeypatch):
    async def upstream():
        yield _chunk({"content": "before error"})
        yield "data: {\"error\": {\"message\": \"upstream exploded\"}}\n\n"

    chunks, calls = _run_stream(monkeypatch, upstream)
    events = _parse_sse(chunks)

    error_events = [p for t, p in events if t == "error"]
    assert error_events and "upstream exploded" in error_events[0]["error"]["message"]
    assert not any(t == "message_stop" for t, _ in events)
    assert calls["settle"][0]["kwargs"]["status"] == "error"


def test_stream_supplies_reasoning_only_turn_as_success(monkeypatch):
    async def upstream():
        yield _chunk({"reasoning_content": "thinking..."})

    _, calls = _run_stream(monkeypatch, upstream)
    assert calls["settle"][0]["kwargs"].get("status") is None
    assert calls["failure"] == []


def test_openai_to_claude_tolerates_malformed_tool_arguments():
    converted = _openai_to_claude({
        "choices": [{
            "message": {
                "content": None,
                "tool_calls": [{
                    "id": "call_1",
                    "function": {"name": "Bash", "arguments": ""},
                }],
            },
            "finish_reason": "tool_calls",
        }],
        "usage": {},
    }, "glm-5.3")

    block = converted["content"][0]
    assert block["type"] == "tool_use"
    assert block["input"] == {}
    assert converted["stop_reason"] == "tool_use"


def test_claude_to_openai_keeps_images_inside_tool_result():
    converted = _claude_to_openai({
        "model": "glm-5.3",
        "max_tokens": 64,
        "messages": [{
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": "call_1",
                "content": [
                    {"type": "text", "text": "screenshot"},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}},
                ],
            }],
        }],
    })

    assert converted["messages"][0] == {"role": "tool", "tool_call_id": "call_1", "content": "screenshot"}
    assert converted["messages"][1]["role"] == "user"
    assert converted["messages"][1]["content"][0]["type"] == "image_url"
    assert converted["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_claude_to_openai_maps_tool_choice_none_and_auto():
    base = {
        "model": "glm-5.3",
        "max_tokens": 64,
        "tools": [{"name": "lookup", "input_schema": {"type": "object"}}],
        "messages": [{"role": "user", "content": "hi"}],
    }

    assert _claude_to_openai({**base, "tool_choice": {"type": "none"}})["tool_choice"] == "none"
    assert _claude_to_openai({**base, "tool_choice": {"type": "auto"}})["tool_choice"] == "auto"
    assert _claude_to_openai({**base, "tool_choice": {"type": "any"}})["tool_choice"] == {"type": "required"}


def test_claude_to_openai_skips_thinking_only_assistant_turns():
    converted = _claude_to_openai({
        "model": "glm-5.3",
        "messages": [
            {"role": "assistant", "content": [{"type": "thinking", "thinking": "internal"}]},
            {"role": "user", "content": "continue"},
        ],
    })

    assert all(message["role"] != "assistant" for message in converted["messages"])


def test_estimate_input_tokens_counts_text_and_tools():
    estimate = _estimate_anthropic_input_tokens({
        "model": "glm-5.3",
        "system": "You are Claude Code.",
        "messages": [{"role": "user", "content": "hello world"}],
        "tools": [{
            "name": "Read",
            "description": "read a file",
            "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}},
        }],
    })

    assert estimate > 0


def test_stream_native_claude_forwards_events_and_settles(monkeypatch):
    calls = _patch_stream_deps(monkeypatch)

    native_events = [
        ("message_start", {
            "type": "message_start",
            "message": {
                "id": "msg_upstream",
                "type": "message",
                "role": "assistant",
                "model": "claude-upstream",
                "content": [],
                "stop_reason": None,
                "usage": {"input_tokens": 100, "output_tokens": 1},
            },
        }),
        ("content_block_start", {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "tool_use", "id": "toolu_1", "name": "Read", "input": {}},
        }),
        ("content_block_delta", {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "input_json_delta", "partial_json": '{"file_path":"/tmp/a.py"}'},
        }),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {
            "type": "message_delta",
            "delta": {"stop_reason": "tool_use", "stop_sequence": None},
            "usage": {"output_tokens": 12},
        }),
        ("message_stop", {"type": "message_stop"}),
    ]

    async def upstream():
        for _event_type, payload in native_events:
            yield f"data: {json.dumps(payload)}\n\n"

    async def scenario():
        gen = _stream_native_claude(
            upstream(), "claude-public", "msg_public",
            api_key=None,
            channel=SimpleNamespace(id="ch-native", name="native", provider="anthropic"),
            channel_model=SimpleNamespace(model_name="claude-public"),
            request_id="req-native",
            user_group="",
            group_ratios=None,
            pre_amount=0.0,
        )
        return await _collect(gen)

    chunks = asyncio.run(scenario())
    events = _parse_sse(chunks)

    assert events[0][0] == "message_start"
    assert events[0][1]["message"]["id"] == "msg_public"
    assert events[0][1]["message"]["model"] == "claude-public"
    assert any(t == "content_block_start" and p["content_block"]["type"] == "tool_use" for t, p in events)
    assert any(t == "message_delta" and p["delta"]["stop_reason"] == "tool_use" for t, p in events)
    assert events[-1][0] == "message_stop"
    assert calls["settle"][0]["args"][4] == 100
    assert calls["settle"][0]["args"][5] == 12
    assert calls["settle"][0]["kwargs"].get("status") is None
    assert calls["released"] == ["ch-native"]


def _make_provider():
    return AnthropicProvider(
        SimpleNamespace(base_url="https://anthropic.example/v1", api_key="secret", timeout_seconds=30),
        SimpleNamespace(model_name="claude-public", upstream_model="claude-upstream"),
    )


def test_openai_to_anthropic_converts_tools_and_tool_messages():
    provider = _make_provider()
    converted = provider._openai_to_anthropic({
        "model": "claude-public",
        "max_tokens": 128,
        "tools": [{
            "type": "function",
            "function": {
                "name": "Read",
                "description": "read a file",
                "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}}},
            },
        }],
        "tool_choice": "auto",
        "messages": [
            {"role": "user", "content": "read /tmp/a.py"},
            {"role": "assistant", "content": None, "tool_calls": [{
                "id": "call_1",
                "type": "function",
                "function": {"name": "Read", "arguments": '{"file_path":"/tmp/a.py"}'},
            }]},
            {"role": "tool", "tool_call_id": "call_1", "content": "print(1)"},
        ],
    })

    assert converted["tools"][0]["name"] == "Read"
    assert converted["tool_choice"] == {"type": "auto"}
    assistant = converted["messages"][1]
    assert assistant["role"] == "assistant"
    assert assistant["content"][0] == {
        "type": "tool_use",
        "id": "call_1",
        "name": "Read",
        "input": {"file_path": "/tmp/a.py"},
    }
    tool_message = converted["messages"][2]
    assert tool_message["role"] == "user"
    assert tool_message["content"][0] == {
        "type": "tool_result",
        "tool_use_id": "call_1",
        "content": "print(1)",
    }


def test_anthropic_to_openai_converts_tool_use_to_tool_calls():
    provider = _make_provider()
    converted = provider._anthropic_to_openai({
        "id": "msg_1",
        "content": [
            {"type": "text", "text": "working"},
            {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": "ls"}},
        ],
        "stop_reason": "tool_use",
        "usage": {"input_tokens": 10, "output_tokens": 5},
    })

    message = converted["choices"][0]["message"]
    assert message["content"] == "working"
    assert message["tool_calls"][0]["id"] == "toolu_1"
    assert message["tool_calls"][0]["function"]["name"] == "Bash"
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"command": "ls"}
    assert converted["choices"][0]["finish_reason"] == "tool_calls"


def test_anthropic_to_openai_maps_max_tokens():
    provider = _make_provider()
    converted = provider._anthropic_to_openai({
        "id": "msg_2",
        "content": [{"type": "text", "text": "partial"}],
        "stop_reason": "max_tokens",
        "usage": {"input_tokens": 10, "output_tokens": 5},
    })
    assert converted["choices"][0]["finish_reason"] == "length"


@pytest.mark.asyncio
async def test_anthropic_provider_stream_converts_tool_use_to_tool_calls():
    """Anthropic 渠道的 /v1/chat/completions 流式也必须保留工具调用。"""
    provider = _make_provider()

    anthropic_events = [
        {"type": "message_start", "message": {"usage": {"input_tokens": 10, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0,
         "content_block": {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {}}},
        {"type": "content_block_delta", "index": 0,
         "delta": {"type": "input_json_delta", "partial_json": '{"command":"ls"}'}},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 5}},
        {"type": "message_stop"},
    ]

    class _FakeResponse:
        status_code = 200

        async def aread(self):
            return b""

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            for event in anthropic_events:
                yield f"data: {json.dumps(event)}"

    class _FakeStreamContext:
        async def __aenter__(self):
            return _FakeResponse()

        async def __aexit__(self, *args):
            return False

    class _FakeClient:
        def stream(self, *args, **kwargs):
            return _FakeStreamContext()

    async def fake_get_client():
        return _FakeClient()

    provider._get_client = fake_get_client

    chunks = [
        chunk
        async for chunk in provider.chat_completions_stream({
            "model": "claude-public",
            "max_tokens": 64,
            "messages": [{"role": "user", "content": "run ls"}],
        })
    ]

    payloads = [json.loads(chunk[6:]) for chunk in chunks if chunk.startswith("data: ") and chunk.strip() != "data: [DONE]"]
    tool_deltas = [
        choice["delta"]["tool_calls"][0]
        for payload in payloads
        for choice in payload.get("choices", [])
        if choice.get("delta", {}).get("tool_calls")
    ]
    finish_reasons = [
        choice["finish_reason"]
        for payload in payloads
        for choice in payload.get("choices", [])
        if choice.get("finish_reason")
    ]

    assert tool_deltas[0]["function"]["name"] == "Bash"
    assert tool_deltas[-1]["function"]["arguments"] == '{"command":"ls"}'
    assert finish_reasons[-1] == "tool_calls"
    assert chunks[-1] == "data: [DONE]\n\n"


def test_anthropic_error_shape_for_messages_path():
    from app.main import _anthropic_error_response

    response = _anthropic_error_response(429, "too many")
    payload = json.loads(response.body)
    assert payload["type"] == "error"
    assert payload["error"]["type"] == "rate_limit_error"
    assert payload["error"]["message"] == "too many"


def test_strip_media_parts_replaces_images_with_note():
    body = {
        "model": "glm-5.3",
        "messages": [
            {"role": "user", "content": [
                {"type": "text", "text": "look"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAA"}},
            ]},
            {"role": "assistant", "content": "ok"},
        ],
    }

    stripped = msg_mod._strip_media_parts(body)

    assert stripped is not None
    parts = stripped["messages"][0]["content"]
    assert all(part["type"] != "image_url" for part in parts)
    assert any("omitted" in part.get("text", "") for part in parts)
    # 原请求体不被修改
    assert body["messages"][0]["content"][1]["type"] == "image_url"


def test_detects_media_content_rejection():
    import httpx

    request = httpx.Request("POST", "https://upstream.example/v1/chat/completions")
    response = httpx.Response(
        400,
        request=request,
        json={"error": {"message": "messages.content.type 参数非法，取值范围 ['text']"}},
    )
    assert msg_mod._is_media_content_rejection(
        httpx.HTTPStatusError("bad request", request=request, response=response)
    )

    other = httpx.Response(400, request=request, json={"error": {"message": "tool_calls must be followed by tool messages"}})
    assert not msg_mod._is_media_content_rejection(
        httpx.HTTPStatusError("bad request", request=request, response=other)
    )


@pytest.mark.asyncio
async def test_messages_stream_retries_without_media_when_channel_rejects_images(monkeypatch):
    """渠道只支持 text 时，带图请求自动降级重试，而不是整轮失败。"""
    import httpx
    from starlette.requests import Request

    calls = _patch_stream_deps(monkeypatch)
    seen_bodies = []

    def _has_media(body):
        for message in body.get("messages") or []:
            content = message.get("content")
            if isinstance(content, list) and any(
                isinstance(part, dict) and part.get("type") in {"image_url", "file"}
                for part in content
            ):
                return True
        return False

    class FakeProvider:
        async def chat_completions_stream(self, body):
            seen_bodies.append(body)
            if _has_media(body):
                request = httpx.Request("POST", "https://upstream.example/v1/chat/completions")
                response = httpx.Response(
                    400,
                    request=request,
                    json={"error": {"message": "messages.content.type 参数非法，取值范围 ['text']"}},
                )
                raise httpx.HTTPStatusError("bad request", request=request, response=response)
            yield _chunk({"content": "ok without image"})
            yield _chunk({}, finish="stop")

    channel = SimpleNamespace(id="ch-1", name="text-only", provider="openai", status="active")
    channel_model = SimpleNamespace(
        model_name="glm-5.3-coding",
        upstream_model="glm-upstream",
        channel_id="ch-1",
        published_model=None,
    )

    async def select_channel(db, model_name, exclude_channel_ids=None):
        return channel, channel_model

    async def allow_rate_limit(*args, **kwargs):
        return True

    monkeypatch.setattr(msg_mod.ChannelRouter, "select_channel", select_channel)
    monkeypatch.setattr(msg_mod, "get_provider", lambda *_: FakeProvider())
    monkeypatch.setattr(msg_mod, "check_rate_limit", allow_rate_limit)

    payload = json.dumps({
        "model": "glm-5.3-coding",
        "stream": True,
        "max_tokens": 128,
        "messages": [
            {"role": "user", "content": "read the screenshot"},
            {"role": "assistant", "content": [{
                "type": "tool_use", "id": "call_1", "name": "Read", "input": {"file_path": "/tmp/a.png"},
            }]},
            {"role": "user", "content": [{
                "type": "tool_result",
                "tool_use_id": "call_1",
                "content": [
                    {"type": "text", "text": "screenshot"},
                    {"type": "image", "source": {
                        "type": "base64", "media_type": "image/png", "data": "QUJD",
                    }},
                ],
            }]},
        ],
    }).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/messages",
        "headers": [(b"x-request-id", b"req-media-fallback")],
    }, receive)
    api_key = SimpleNamespace(
        id="key-test",
        allowed_models=None,
        rate_limit=0,
        org_id=None,
        user=SimpleNamespace(group="basic"),
        charge_mode="free",
    )

    response = await msg_mod.create_message(request, api_key=api_key, db=object())
    raw = [chunk async for chunk in response.body_iterator]
    events = _parse_sse(raw)

    assert len(seen_bodies) == 2
    assert _has_media(seen_bodies[0]) is True
    assert _has_media(seen_bodies[1]) is False
    assert any(t == "message_stop" for t, _ in events)
    assert calls["settle"][0]["kwargs"].get("status") is None


@pytest.mark.asyncio
async def test_chat_completions_stream_is_passed_through_unchanged(monkeypatch):
    """zcode 走 OpenAI /v1/chat/completions：SSE 必须原样透传，不能被本次改动影响。"""
    from starlette.requests import Request
    from fastapi import Response
    from app.api.v1 import chat as chat_mod

    upstream_chunks = [
        _chunk({"content": "你"}),
        _chunk({"content": "好"}),
        _chunk({"tool_calls": [{
            "index": 0, "id": "call_1", "type": "function",
            "function": {"name": "Bash", "arguments": '{"command":"ls"}'},
        }]}),
        _chunk({}, finish="tool_calls"),
        "data: [DONE]\n\n",
    ]

    class FakeProvider:
        async def chat_completions_stream(self, body):
            for item in upstream_chunks:
                yield item

    channel = SimpleNamespace(id="ch-1", name="test", provider="openai", status="active")
    channel_model = SimpleNamespace(
        model_name="glm-5.3",
        upstream_model="glm-upstream",
        channel_id="ch-1",
        published_model=None,
    )

    async def select_channel(db, model_name, excluded_channels=None):
        return channel, channel_model

    async def noop(*args, **kwargs):
        return None

    async def allow_rate_limit(*args, **kwargs):
        return True

    async def disable_request_body_log():
        return False

    def close_background(coro):
        close = getattr(coro, "close", None)
        if close:
            close()

    monkeypatch.setattr(chat_mod.ChannelRouter, "select_channel", select_channel)
    monkeypatch.setattr(chat_mod, "get_provider", lambda *_: FakeProvider())
    monkeypatch.setattr(chat_mod, "check_rate_limit", allow_rate_limit)
    monkeypatch.setattr(chat_mod, "is_log_request_body_enabled", disable_request_body_log)
    monkeypatch.setattr(chat_mod, "mark_channel_model_runtime_unavailable", noop)
    monkeypatch.setattr(chat_mod, "mark_channel_model_runtime_available", noop)
    monkeypatch.setattr(chat_mod, "mark_model_runtime_available", noop)
    monkeypatch.setattr(chat_mod, "_fire_and_forget", close_background)
    monkeypatch.setattr(chat_mod, "release_concurrency", noop)

    payload = json.dumps({
        "model": "glm-5.3",
        "stream": True,
        "messages": [{"role": "user", "content": "hi"}],
    }).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/chat/completions",
        "headers": [(b"x-request-id", b"req-openai-passthrough")],
    }, receive)
    api_key = SimpleNamespace(
        id="key-test",
        allowed_models=None,
        rate_limit=0,
        org_id=None,
        user=SimpleNamespace(group="basic"),
        charge_mode="free",
    )

    response = await chat_mod.chat_completions(request, Response(), api_key=api_key, db=object())
    raw = [chunk async for chunk in response.body_iterator]

    assert raw == upstream_chunks
    assert response.headers.get("X-Accel-Buffering") == "no"


@pytest.mark.asyncio
async def test_messages_endpoint_streams_tool_calls(monkeypatch):
    """端到端：/v1/messages 流式必须把 tool_calls 转成 tool_use 下发。"""
    from starlette.requests import Request

    calls = _patch_stream_deps(monkeypatch)

    class FakeProvider:
        async def chat_completions_stream(self, body):
            assert body["model"] == "glm-upstream"
            assert body["tools"][0]["function"]["name"] == "Read"
            yield _chunk({"content": "checking"})
            yield _chunk({"tool_calls": [{
                "index": 0, "id": "call_1", "type": "function",
                "function": {"name": "Read", "arguments": '{"file_path":"/tmp/a.py"}'},
            }]})
            yield _chunk({}, finish="tool_calls")

    channel = SimpleNamespace(id="ch-1", name="test", provider="openai", status="active")
    channel_model = SimpleNamespace(
        model_name="glm-5.3",
        upstream_model="glm-upstream",
        channel_id="ch-1",
        published_model=None,
    )
    provider = FakeProvider()

    async def select_channel(db, model_name, exclude_channel_ids=None):
        return channel, channel_model

    async def allow_rate_limit(*args, **kwargs):
        return True

    monkeypatch.setattr(msg_mod.ChannelRouter, "select_channel", select_channel)
    monkeypatch.setattr(msg_mod, "get_provider", lambda *_: provider)
    monkeypatch.setattr(msg_mod, "check_rate_limit", allow_rate_limit)

    payload = json.dumps({
        "model": "glm-5.3",
        "stream": True,
        "max_tokens": 64,
        "tools": [{
            "name": "Read",
            "description": "read a file",
            "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}},
        }],
        "messages": [{"role": "user", "content": "read /tmp/a.py"}],
    }).encode()

    async def receive():
        return {"type": "http.request", "body": payload, "more_body": False}

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/messages",
        "headers": [(b"x-request-id", b"req-e2e-tools")],
    }, receive)

    api_key = SimpleNamespace(
        id="key-test",
        allowed_models=None,
        rate_limit=0,
        org_id=None,
        user=SimpleNamespace(group="basic"),
        charge_mode="free",
    )

    response = await msg_mod.create_message(request, api_key=api_key, db=object())
    raw = [chunk async for chunk in response.body_iterator]
    events = _parse_sse(raw)

    tool_starts = [p for t, p in events if t == "content_block_start" and p["content_block"]["type"] == "tool_use"]
    message_delta = [p for t, p in events if t == "message_delta"][0]
    assert tool_starts and tool_starts[0]["content_block"]["name"] == "Read"
    assert message_delta["delta"]["stop_reason"] == "tool_use"
    assert calls["settle"][0]["kwargs"].get("status") is None
