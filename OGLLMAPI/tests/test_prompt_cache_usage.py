import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import Response
from fastapi.responses import StreamingResponse
from starlette.requests import Request

from app.api.v1 import chat as chat_module
from app.api.v1 import messages as messages_module
from app.api.v1.messages import _claude_to_openai, _openai_to_claude
from app.core.token_usage import normalize_token_usage
from app.providers.anthropic_provider import AnthropicProvider


def _sse_payload(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


class _DummyStreamProvider:
    def __init__(self, events):
        self.events = events

    async def chat_completions_stream(self, body):
        for event in self.events:
            yield event


class _NativeMessagesProvider:
    def __init__(self):
        self.requests = []

    async def anthropic_messages(self, body):
        self.requests.append(body)
        return {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [{"type": "text", "text": "ok"}],
            "stop_reason": "end_turn",
            "usage": {
                "input_tokens": 4096,
                "output_tokens": 8,
                "cache_creation_input_tokens": 2048,
                "cache_read_input_tokens": 1024,
            },
        }

    async def chat_completions(self, body):
        raise AssertionError("chat/completions fallback should not be used")


def test_normalize_token_usage_handles_claude_cache_fields():
    usage = normalize_token_usage({
        "input_tokens": 3000,
        "output_tokens": 12,
        "cache_creation_input_tokens": 2048,
        "cache_read_input_tokens": 512,
    })

    assert usage["prompt_tokens"] == 5560
    assert usage["completion_tokens"] == 12
    assert usage["cache_creation_input_tokens"] == 2048
    assert usage["cache_read_input_tokens"] == 512
    assert usage["total_tokens"] == 5572


def test_normalize_token_usage_handles_openai_cached_tokens_detail():
    usage = normalize_token_usage({
        "prompt_tokens": 4096,
        "completion_tokens": 32,
        "prompt_tokens_details": {"cached_tokens": 3072},
    })

    assert usage["prompt_tokens"] == 4096
    assert usage["completion_tokens"] == 32
    assert usage["cache_read_input_tokens"] == 3072


def test_claude_messages_conversion_preserves_cache_control_blocks():
    body = {
        "model": "claude-opus-4-7",
        "max_tokens": 16,
        "cache_control": {"type": "ephemeral"},
        "system": [
            {
                "type": "text",
                "text": "stable system prompt",
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "stable user context",
                        "cache_control": {"type": "ephemeral"},
                    },
                    {"type": "text", "text": "dynamic question"},
                ],
            }
        ],
    }

    converted = _claude_to_openai(body)

    assert converted["cache_control"] == {"type": "ephemeral"}
    assert converted["messages"][0]["role"] == "system"
    assert converted["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert converted["messages"][1]["content"][0]["cache_control"] == {"type": "ephemeral"}


def test_openai_to_claude_response_preserves_cache_usage():
    converted = _openai_to_claude(
        {
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 4096,
                "completion_tokens": 10,
                "prompt_tokens_details": {"cached_tokens": 2048},
            },
        },
        "claude-opus-4-7",
    )

    assert converted["usage"]["input_tokens"] == 2048
    assert converted["usage"]["output_tokens"] == 10
    assert converted["usage"]["cache_read_input_tokens"] == 2048


def test_claude_tools_are_translated_to_openai_function_tools():
    converted = _claude_to_openai({
        "model": "glm-5.3",
        "max_tokens": 32,
        "tools": [{
            "name": "lookup",
            "description": "Look up a value",
            "input_schema": {
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
            },
        }],
        "tool_choice": {"type": "tool", "name": "lookup"},
        "messages": [{"role": "user", "content": "find it"}],
    })

    assert converted["tools"] == [{
        "type": "function",
        "function": {
            "name": "lookup",
            "description": "Look up a value",
            "parameters": {
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
            },
        },
    }]
    assert converted["tool_choice"] == {
        "type": "function",
        "function": {"name": "lookup"},
    }


def test_claude_tool_use_and_result_are_translated_to_openai_messages():
    converted = _claude_to_openai({
        "model": "glm-5.3",
        "messages": [
            {"role": "assistant", "content": [{
                "type": "tool_use", "id": "call_1", "name": "lookup", "input": {"key": "x"},
            }]},
            {"role": "user", "content": [{
                "type": "tool_result", "tool_use_id": "call_1", "content": "value",
            }]},
        ],
    })

    assert converted["messages"][0]["tool_calls"][0]["function"]["arguments"] == '{"key": "x"}'
    assert converted["messages"][1] == {
        "role": "tool", "tool_call_id": "call_1", "content": "value",
    }


def test_anthropic_provider_preserves_cache_control_and_maps_usage():
    provider = AnthropicProvider(
        SimpleNamespace(base_url="https://anthropic.example/v1", api_key="secret", timeout_seconds=30),
        SimpleNamespace(model_name="claude-opus-4-7", upstream_model="claude-opus-4-7"),
    )

    anthropic_body = provider._openai_to_anthropic({
        "model": "claude-opus-4-7",
        "max_tokens": 16,
        "cache_control": {"type": "ephemeral"},
        "messages": [
            {
                "role": "system",
                "content": [
                    {
                        "type": "text",
                        "text": "stable system prompt",
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
            },
            {
                "role": "user",
                "content": [{"type": "text", "text": "question"}],
            },
        ],
    })
    assert anthropic_body["cache_control"] == {"type": "ephemeral"}
    assert anthropic_body["system"][0]["cache_control"] == {"type": "ephemeral"}

    openai_response = provider._anthropic_to_openai({
        "id": "msg_test",
        "content": [{"type": "text", "text": "ok"}],
        "stop_reason": "end_turn",
        "usage": {
            "input_tokens": 3000,
            "output_tokens": 8,
            "cache_creation_input_tokens": 2048,
            "cache_read_input_tokens": 0,
        },
    })
    assert openai_response["usage"]["prompt_tokens"] == 5048
    assert openai_response["usage"]["completion_tokens"] == 8
    assert openai_response["usage"]["cache_creation_input_tokens"] == 2048


@pytest.mark.asyncio
async def test_messages_endpoint_uses_native_messages_and_records_cache_usage(monkeypatch):
    channel = SimpleNamespace(id="ch-cache", name="cache-channel", status="active")
    channel_model = SimpleNamespace(
        model_name="claude-opus-4-7",
        upstream_model="claude-opus-4-7-upstream",
        channel_id="ch-cache",
        published_model=None,
    )
    provider = _NativeMessagesProvider()
    records = []

    async def select_channel(db, model_name, exclude_channel_ids=None):
        return channel, channel_model

    async def noop(*args, **kwargs):
        return None

    async def allow_rate_limit(*args, **kwargs):
        return True

    async def capture_settle(*args, **kwargs):
        records.append({"args": args, "kwargs": kwargs})

    monkeypatch.setattr(messages_module.ChannelRouter, "select_channel", select_channel)
    monkeypatch.setattr(messages_module, "get_provider", lambda *_: provider)
    monkeypatch.setattr(messages_module, "check_rate_limit", allow_rate_limit)
    monkeypatch.setattr(messages_module, "mark_channel_model_runtime_available", noop)
    monkeypatch.setattr(messages_module, "mark_model_runtime_available", noop)
    monkeypatch.setattr(messages_module, "release_concurrency", noop)
    monkeypatch.setattr(messages_module, "sync_record_and_settle", capture_settle)

    body = json.dumps({
        "model": "claude-opus-4-7",
        "max_tokens": 8,
        "cache_control": {"type": "ephemeral"},
        "system": [
            {
                "type": "text",
                "text": "stable",
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": [{"role": "user", "content": "hi"}],
    }).encode()

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/messages",
        "headers": [(b"x-request-id", b"req-native-cache")],
    }, receive)
    api_key = SimpleNamespace(
        id="key-test",
        allowed_models=None,
        rate_limit=0,
        org_id=None,
        user=SimpleNamespace(group="basic"),
        charge_mode="free",
    )

    response = await messages_module.create_message(request, api_key=api_key, db=object())

    assert response["model"] == "claude-opus-4-7"
    assert provider.requests[0]["model"] == "claude-opus-4-7-upstream"
    assert provider.requests[0]["cache_control"] == {"type": "ephemeral"}
    assert provider.requests[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert records[0]["args"][3] == "messages"
    assert records[0]["args"][4] == 7168
    assert records[0]["args"][5] == 8
    assert records[0]["kwargs"]["cache_creation_tokens"] == 2048
    assert records[0]["kwargs"]["cache_read_tokens"] == 1024


@pytest.mark.asyncio
async def test_chat_stream_records_prompt_cache_tokens(monkeypatch):
    channel = SimpleNamespace(id="ch-cache", name="cache-channel", status="active")
    channel_model = SimpleNamespace(
        model_name="claude-opus-4-7",
        upstream_model="claude-opus-4-7",
        channel_id="ch-cache",
        published_model=None,
    )
    records = []
    tasks = []

    async def select_channel(db, model_name, excluded_channels=None):
        return channel, channel_model

    async def noop(*args, **kwargs):
        return None

    async def allow_rate_limit(*args, **kwargs):
        return True

    async def disable_request_body_log():
        return False

    async def capture_usage(*args, **kwargs):
        records.append({"args": args, "kwargs": kwargs})

    def run_background(coro):
        tasks.append(asyncio.create_task(coro))

    monkeypatch.setattr(chat_module.ChannelRouter, "select_channel", select_channel)
    monkeypatch.setattr(chat_module, "get_provider", lambda *_: _DummyStreamProvider([
        _sse_payload({"choices": [{"delta": {"content": "ok"}, "finish_reason": None}]}),
        _sse_payload({
            "choices": [],
            "usage": {
                "prompt_tokens": 4096,
                "completion_tokens": 2,
                "cache_creation_input_tokens": 2048,
                "cache_read_input_tokens": 1024,
            },
        }),
        "data: [DONE]\n\n",
    ]))
    monkeypatch.setattr(chat_module, "check_rate_limit", allow_rate_limit)
    monkeypatch.setattr(chat_module, "is_log_request_body_enabled", disable_request_body_log)
    monkeypatch.setattr(chat_module, "mark_channel_model_runtime_available", noop)
    monkeypatch.setattr(chat_module, "mark_model_runtime_available", noop)
    monkeypatch.setattr(chat_module, "_async_report_success", noop)
    monkeypatch.setattr(chat_module, "_async_record_usage", capture_usage)
    monkeypatch.setattr(chat_module, "_fire_and_forget", run_background)

    body = json.dumps({
        "model": "claude-opus-4-7",
        "stream": True,
        "messages": [{"role": "user", "content": "hi"}],
    }).encode()

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/chat/completions",
        "headers": [(b"x-request-id", b"req-cache-stream")],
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
    async for _ in response.body_iterator:
        pass
    if tasks:
        await asyncio.gather(*tasks)

    usage_records = [record for record in records if record["args"][3] == "chat"]
    assert len(usage_records) == 1
    assert usage_records[0]["args"][4] == 4096
    assert usage_records[0]["args"][5] == 2
    assert usage_records[0]["kwargs"]["cache_creation_tokens"] == 2048
    assert usage_records[0]["kwargs"]["cache_read_tokens"] == 1024
