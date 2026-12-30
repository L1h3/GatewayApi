"""POST /v1/messages — Claude 原生格式兼容

接收 Anthropic Claude 格式请求，内部转为 OpenAI 格式走统一路由，
响应转回 Claude 格式返回。支持流式和非流式。

流式转换必须完整复刻 Anthropic 的事件语义，尤其是 tool_use 内容块：
Claude Code 等 agent 客户端依赖 ``stop_reason=tool_use`` 才会继续执行
工具；只转发文本会让它们在复杂任务中途“正常结束”。
"""

import json
import time
import uuid
import asyncio
import logging
import copy

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, async_session
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.model_availability import (
    has_non_empty_chat_output,
    mark_channel_model_runtime_available,
    mark_channel_model_runtime_unavailable,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
)
from app.core.router import ChannelRouter, release_concurrency
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption
from app.core.request_id import get_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.token_usage import normalize_token_usage
from app.core.user_errors import concise_model_error, is_request_payload_error, model_recheck_guidance, pick_primary_failure_reason
from app.core.model_provider_utils import apply_sku_fixed_parameters
from app.models.api_key import ApiKey
from app.providers import get_provider
from app.api.v1.chat import _iter_buffered_stream, _prepare_chat_stream

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10
# 与 /v1/chat/completions 对齐：复杂任务的首 token 延迟经常超过渠道默认的
# 30 秒，读超时太短会在生成中途直接掐断 SSE。
MIN_MESSAGES_UPSTREAM_TIMEOUT_SECONDS = 120.0

_STOP_REASON_MAP = {
    "stop": "end_turn",
    "length": "max_tokens",
    "tool_calls": "tool_use",
    "function_call": "tool_use",
    "content_filter": "refusal",
}

_ANTHROPIC_ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    403: "permission_error",
    404: "not_found_error",
    413: "request_too_large",
    429: "rate_limit_error",
    529: "overloaded_error",
}


def _anthropic_error(
    status_code: int,
    message: str,
    error_type: str | None = None,
    headers: dict | None = None,
) -> JSONResponse:
    """Anthropic 标准错误响应；客户端 SDK 依赖 ``error.type`` 分类。"""
    if not error_type:
        error_type = _ANTHROPIC_ERROR_TYPES.get(
            status_code,
            "api_error" if status_code >= 500 else "invalid_request_error",
        )
    return JSONResponse(
        status_code=status_code,
        headers=headers,
        content={"type": "error", "error": {"type": error_type, "message": message}},
    )


def _safe_json_loads(raw, default=None):
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {} if default is None else default
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        return {} if default is None else default
    return parsed


def _tool_arguments_json(value) -> str:
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value if value is not None else {}, ensure_ascii=False)
    except (TypeError, ValueError):
        return "{}"


def _sanitize_streamed_tool_arguments(raw: str) -> str:
    """输入侧 partial_json 必须是合法 JSON，否则 Anthropic SDK 在收口时崩溃。"""
    text = raw or ""
    if not text.strip():
        return "{}"
    try:
        json.loads(text)
        return text
    except (TypeError, ValueError, json.JSONDecodeError):
        logger.warning("[messages] discarding malformed streamed tool arguments: %r", text[:200])
        return "{}"


def _estimate_text_tokens(text: str) -> int:
    if not text:
        return 0
    cjk = 0
    other = 0
    for char in text:
        if (
            "\u4e00" <= char <= "\u9fff"
            or "\u3040" <= char <= "\u30ff"
            or "\uac00" <= char <= "\ud7af"
        ):
            cjk += 1
        else:
            other += 1
    return cjk + (other + 3) // 4


def _estimate_block_tokens(value) -> int:
    if isinstance(value, str):
        return _estimate_text_tokens(value)
    if isinstance(value, list):
        return sum(_estimate_block_tokens(item) for item in value)
    if not isinstance(value, dict):
        return 0

    block_type = value.get("type")
    if block_type in {"text", "thinking"}:
        return _estimate_text_tokens(str(value.get("text") or value.get("thinking") or ""))
    if block_type == "image":
        # 没有尺寸信息时按 Anthropic 中等图片的典型开销估算。
        return 1600
    if block_type == "document":
        source = value.get("source") or {}
        data = source.get("data") or ""
        return max(500, len(data) // 6) if data else 500
    if block_type == "tool_use":
        return _estimate_text_tokens(str(value.get("name") or "")) + _estimate_text_tokens(_tool_arguments_json(value.get("input")))
    if block_type == "tool_result":
        return _estimate_block_tokens(value.get("content"))
    return 0


def _estimate_anthropic_input_tokens(body: dict) -> int:
    """本地估算输入 token。

    OpenAI 兼容上游只在流末尾返回 usage，而 Anthropic 的 ``message_start``
    必须给出输入 token（Claude Code 用它判断上下文占用/自动压缩）。
    估算值比固定 0 更接近真实语义。
    """
    if not isinstance(body, dict):
        return 0
    total = _estimate_block_tokens(body.get("system"))
    for message in body.get("messages") or []:
        if isinstance(message, dict):
            total += _estimate_block_tokens(message.get("content"))
    for tool in body.get("tools") or []:
        if not isinstance(tool, dict):
            continue
        total += _estimate_text_tokens(str(tool.get("name") or ""))
        total += _estimate_text_tokens(str(tool.get("description") or ""))
        total += _estimate_text_tokens(_tool_arguments_json(tool.get("input_schema")))
    return max(0, total)


def _messages_upstream_timeout(channel) -> float:
    configured = float(getattr(channel, "timeout_seconds", 0) or 0)
    return max(configured, MIN_MESSAGES_UPSTREAM_TIMEOUT_SECONDS)


def _patch_dangling_tool_calls(messages: list) -> None:
    """为没有收到结果的 assistant tool_calls 合成占位 tool 消息。

    Claude 客户端在工具调用被中断/取消时，历史里会留下没有对应
    tool_result 的 tool_use；Anthropic 上游容忍这种历史，但 OpenAI 格式
    的严格上游（DeepSeek 官方等）会以 400 拒收「tool_calls 必须跟随
    tool 消息」。这里为缺失的 id 合成一条已取消的 tool 消息，使残缺
    会话可以在网关侧自愈，客户端无需重开会话。
    """
    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict) or msg.get("role") != "assistant":
            continue
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            continue
        expected = [tc.get("id") for tc in tool_calls if isinstance(tc, dict) and tc.get("id")]
        if not expected:
            continue
        answered = set()
        for later in messages[idx + 1:]:
            if isinstance(later, dict) and later.get("role") == "assistant":
                break
            if isinstance(later, dict) and later.get("role") == "tool":
                answered.add(later.get("tool_call_id"))
        missing = [tid for tid in expected if tid not in answered]
        if not missing:
            continue
        synthesized = [
            {"role": "tool", "tool_call_id": tid, "content": "（工具调用已被用户取消，未记录到执行结果。）"}
            for tid in missing
        ]
        messages[idx + 1:idx + 1] = synthesized


def _anthropic_image_to_openai(block: dict) -> dict | None:
    source = block.get("source") or {}
    if source.get("type") == "base64":
        media_type = source.get("media_type") or "image/png"
        data = source.get("data") or ""
        if data:
            return {
                "type": "image_url",
                "image_url": {"url": f"data:{media_type};base64,{data}"},
            }
    elif source.get("type") == "url":
        url = source.get("url") or ""
        if url:
            return {"type": "image_url", "image_url": {"url": url}}
    return None


def _anthropic_document_to_openai(block: dict) -> dict | None:
    source = block.get("source") or {}
    if source.get("type") == "base64":
        media_type = source.get("media_type") or "application/pdf"
        data = source.get("data") or ""
        if data:
            return {
                "type": "file",
                "file": {"file_data": f"data:{media_type};base64,{data}"},
            }
    return None


def _split_tool_result_content(block: dict) -> tuple[str, list[dict]]:
    """拆出 tool_result 的文本与图片/文档。

    OpenAI 的 tool 消息只支持文本；Claude Code 的截图类工具会把图片放在
    tool_result 里。图片不能丢，否则模型“看不见”工具结果。这里把媒体部分
    收集起来，随后作为一条 user 消息紧跟在 tool 消息之后。
    """
    content = block.get("content")
    texts: list[str] = []
    media: list[dict] = []

    if isinstance(content, str):
        texts.append(content)
    elif isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                if item is not None:
                    texts.append(str(item))
                continue
            item_type = item.get("type")
            if item_type == "text":
                texts.append(str(item.get("text") or ""))
            elif item_type == "image":
                part = _anthropic_image_to_openai(item)
                if part:
                    media.append(part)
            elif item_type == "document":
                part = _anthropic_document_to_openai(item)
                if part:
                    media.append(part)
            elif item_type == "tool_result":
                nested_text, nested_media = _split_tool_result_content(item)
                if nested_text:
                    texts.append(nested_text)
                media.extend(nested_media)
    elif content is not None:
        texts.append(str(content))

    text = "\n".join(part for part in texts if part)
    if block.get("is_error"):
        text = f"Error: {text}" if text else "Error: tool execution failed"
    return text, media


def _convert_tool_choice(choice):
    if not isinstance(choice, dict):
        return choice
    choice_type = choice.get("type")
    if choice_type == "tool":
        return {"type": "function", "function": {"name": choice.get("name", "")}}
    if choice_type == "any":
        return {"type": "required"}
    if choice_type == "auto":
        return "auto"
    if choice_type == "none":
        return "none"
    return copy.deepcopy(choice)


def _claude_to_openai(body: dict) -> dict:
    """Convert an Anthropic Messages request to OpenAI chat/completions.

    Claude Desktop sends Anthropic tool objects (``input_schema`` and
    ``tool_use``/``tool_result`` blocks).  OpenAI-compatible upstreams expect
    function tools and ``tool_calls``/``tool`` messages instead.  Passing the
    Anthropic objects through unchanged makes providers such as GLM reject the
    request with HTTP 400, even though a plain curl request works.
    """
    messages = []

    # Claude 的 system 是顶层字段
    system = body.get("system")
    if system:
        if isinstance(system, str):
            messages.append({"role": "system", "content": system})
        elif isinstance(system, list):
            messages.append({"role": "system", "content": copy.deepcopy(system)})

    # 转换 messages。工具结果要拆成 OpenAI 的独立 tool 消息。
    for msg in body.get("messages") or []:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role", "user")
        content = msg.get("content")

        if isinstance(content, str):
            messages.append({"role": role, "content": content})
            continue
        if content is None:
            messages.append({"role": role, "content": ""})
            continue
        if not isinstance(content, list):
            messages.append({"role": role, "content": content})
            continue

        text_blocks = []
        tool_calls = []
        tool_results = []
        tool_result_media = []
        media_parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type == "text":
                text = block.get("text", "")
                if text:
                    text_block = {"type": "text", "text": text}
                    if "cache_control" in block:
                        text_block["cache_control"] = copy.deepcopy(block["cache_control"])
                    text_blocks.append(text_block)
            elif block_type == "image":
                part = _anthropic_image_to_openai(block)
                if part:
                    media_parts.append(part)
            elif block_type == "document":
                part = _anthropic_document_to_openai(block)
                if part:
                    media_parts.append(part)
            elif block_type == "tool_use":
                tool_calls.append({
                    "id": block.get("id", ""),
                    "type": "function",
                    "function": {
                        "name": block.get("name", ""),
                        "arguments": _tool_arguments_json(block.get("input", {})),
                    },
                })
            elif block_type == "tool_result":
                result_text, result_media = _split_tool_result_content(block)
                tool_results.append({
                    "role": "tool",
                    "tool_call_id": block.get("tool_use_id", ""),
                    "content": result_text,
                })
                tool_result_media.extend(result_media)
            # thinking / redacted_thinking 等块对 OpenAI 上游无意义，直接丢弃。

        if role == "assistant":
            if tool_calls:
                messages.append({
                    "role": "assistant",
                    "content": text_blocks or None,
                    "tool_calls": tool_calls,
                })
            elif text_blocks or media_parts:
                messages.append({"role": role, "content": text_blocks + media_parts})
            # 只有 thinking 的 assistant 轮次没有可下发内容；严格上游会拒收
            # 空 assistant 消息，直接跳过。
            continue

        if tool_results:
            # tool 消息必须紧跟 assistant 的 tool_calls（DeepSeek 等严格
            # 上游校验顺序），本轮的用户文本放在 tool 结果之后。
            messages.extend(tool_results)
            followup_parts = list(text_blocks) + list(tool_result_media) + list(media_parts)
            if followup_parts:
                messages.append({"role": role, "content": followup_parts})
            continue

        parts = text_blocks + media_parts
        messages.append({"role": role, "content": parts if parts else ""})

    _patch_dangling_tool_calls(messages)

    result = {
        "model": body.get("model"),
        "messages": messages,
        "max_tokens": body.get("max_tokens", 4096),
        "stream": body.get("stream", False),
    }

    # 可选参数
    if "temperature" in body:
        result["temperature"] = body["temperature"]
    if "top_p" in body:
        result["top_p"] = body["top_p"]
    if body.get("stop_sequences"):
        result["stop"] = body["stop_sequences"]
    if body.get("tools"):
        tools = []
        for tool in body["tools"]:
            if not isinstance(tool, dict):
                continue
            # Anthropic custom tools: name/description/input_schema.
            # OpenAI-compatible APIs require type=function plus a nested
            # function.parameters object.  Already-converted OpenAI tools are
            # kept as-is so this endpoint remains usable by other clients.
            if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
                tools.append(copy.deepcopy(tool))
                continue
            # Claude server tools (computer/bash/text-editor/web-search) have
            # no OpenAI function equivalent.  Do not invent a function for
            # them: sending their Anthropic schema to GLM is what caused the
            # upstream 400s seen in production.
            if tool.get("type") and tool.get("type") not in {"custom", "function"}:
                continue
            name = tool.get("name")
            if name:
                tools.append({
                    "type": "function",
                    "function": {
                        "name": name,
                        "description": tool.get("description", ""),
                        "parameters": copy.deepcopy(tool.get("input_schema") or {
                            "type": "object",
                            "properties": {},
                        }),
                    },
                })
        if tools:
            result["tools"] = tools
    if body.get("tool_choice") and result.get("tools"):
        result["tool_choice"] = _convert_tool_choice(body["tool_choice"])
    if body.get("cache_control"):
        result["cache_control"] = copy.deepcopy(body["cache_control"])

    return result


def _openai_to_claude(resp: dict, model: str) -> dict:
    """Convert OpenAI response to Claude message format"""
    choices = resp.get("choices") or []
    choice = choices[0] if choices else {}
    message = choice.get("message") or {}
    usage = normalize_token_usage(resp.get("usage", {}))

    # finish_reason 映射
    fr = choice.get("finish_reason", "")
    stop_reason = _STOP_REASON_MAP.get(fr, "end_turn")

    # 构建 content blocks
    content = []
    text = message.get("content")
    if isinstance(text, list):
        text = "".join(
            str(item.get("text") or "")
            for item in text
            if isinstance(item, dict)
        )
    if text:
        content.append({"type": "text", "text": text})

    tool_calls = list(message.get("tool_calls") or [])
    if not tool_calls and isinstance(message.get("function_call"), dict):
        tool_calls = [{"id": "", "function": message["function_call"]}]
    for tc in tool_calls:
        if not isinstance(tc, dict):
            continue
        function = tc.get("function") or {}
        content.append({
            "type": "tool_use",
            "id": tc.get("id") or f"toolu_{uuid.uuid4().hex[:24]}",
            "name": function.get("name", ""),
            "input": _safe_json_loads(function.get("arguments")),
        })
    if tool_calls:
        stop_reason = "tool_use"

    return {
        "id": f"msg_{uuid.uuid4().hex[:24]}",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": max(
                0,
                usage["prompt_tokens"]
                - usage["cache_creation_input_tokens"]
                - usage["cache_read_input_tokens"],
            ),
            "output_tokens": usage["completion_tokens"],
            "cache_creation_input_tokens": usage["cache_creation_input_tokens"],
            "cache_read_input_tokens": usage["cache_read_input_tokens"],
        },
    }


def _claude_message_has_output(resp: dict) -> bool:
    for block in resp.get("content", []) or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and str(block.get("text", "")).strip():
            return True
        if block.get("type") in {"tool_use", "server_tool_use", "web_search_tool_result"}:
            return True
    return False


def _native_messages_unavailable_error(error: Exception) -> bool:
    if not isinstance(error, httpx.HTTPStatusError):
        return False
    response = error.response
    return bool(response is not None and response.status_code in {404, 405, 501})


def _supports_native_messages_stream(channel) -> bool:
    """显式选择走 Anthropic 原生流式透传的渠道。

    默认只有 provider=anthropic 的渠道启用；OpenAI 兼容渠道若自身也实现了
    ``/v1/messages``，可在渠道 ``extra_config`` 里设置
    ``anthropic_native_stream=true`` 打开（失败会自动回退到转换链路）。
    """
    extra = getattr(channel, "extra_config", None) or {}
    if isinstance(extra, dict) and "anthropic_native_stream" in extra:
        return bool(extra.get("anthropic_native_stream"))
    return getattr(channel, "provider", "") == "anthropic"


async def _call_native_messages_if_available(provider, body: dict) -> dict | None:
    native_call = getattr(provider, "anthropic_messages", None)
    if not native_call:
        return None
    try:
        return await native_call(body)
    except Exception as error:
        if _native_messages_unavailable_error(error):
            logger.info("Native Anthropic messages endpoint unavailable; falling back to chat/completions")
            return None
        raise


async def _open_native_messages_stream(provider, channel, body: dict):
    """打开原生 Anthropic SSE；不支持时返回 None 走 OpenAI 转换链路。"""
    if not _supports_native_messages_stream(channel):
        return None
    stream_call = getattr(provider, "anthropic_messages_stream", None)
    if not stream_call:
        return None

    stream = stream_call(body)
    iterator = stream.__aiter__()
    try:
        first_frame = await iterator.__anext__()
    except StopAsyncIteration:
        raise ValueError("流式响应内容为空")
    except Exception as error:
        close = getattr(iterator, "aclose", None)
        if close:
            await close()
        if _native_messages_unavailable_error(error) and getattr(channel, "provider", "") != "anthropic":
            logger.info(
                "Native Anthropic stream unavailable on channel %s; falling back to chat/completions",
                getattr(channel, "name", channel.id),
            )
            return None
        raise
    return first_frame, iterator


def _sse_event(event_type: str, payload: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _error_event(message: str, error_type: str = "api_error") -> str:
    return _sse_event("error", {"type": "error", "error": {"type": error_type, "message": message}})


def _merge_stream_usage(
    usage: dict,
    state: dict,
) -> dict:
    normalized = normalize_token_usage(usage, state)
    state.update({
        "prompt_tokens": normalized["prompt_tokens"],
        "completion_tokens": normalized["completion_tokens"],
        "cache_creation_input_tokens": normalized["cache_creation_input_tokens"],
        "cache_read_input_tokens": normalized["cache_read_input_tokens"],
    })
    return state


def _delta_text(delta: dict) -> str:
    content = delta.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        fragments = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text:
                    fragments.append(text)
            elif isinstance(item, str):
                fragments.append(item)
        return "".join(fragments)
    return ""


def _collect_tool_call_deltas(delta: dict, tool_calls: dict, order: list) -> None:
    entries = delta.get("tool_calls")
    if not entries and isinstance(delta.get("function_call"), dict):
        entries = [{"index": 0, "id": "", "function": delta["function_call"]}]
    for tool_call in entries or []:
        if not isinstance(tool_call, dict):
            continue
        key = tool_call.get("index")
        if key is None:
            # 部分 OpenAI 兼容上游只在首个分片带 index/id，后续 arguments
            # 分片啥都不带；单工具调用场景直接续写到已有条目。
            if len(tool_calls) == 1 and order:
                key = order[0]
            else:
                key = tool_call.get("id") or len(tool_calls)
        entry = tool_calls.get(key)
        if entry is None:
            entry = {"id": "", "name": "", "arguments": ""}
            tool_calls[key] = entry
            order.append(key)
        if tool_call.get("id"):
            entry["id"] = tool_call["id"]
        function = tool_call.get("function") or {}
        if function.get("name"):
            entry["name"] = function["name"]
        arguments = function.get("arguments")
        if arguments is not None:
            entry["arguments"] += arguments if isinstance(arguments, str) else _tool_arguments_json(arguments)


def _emit_tool_use_blocks(tool_calls: dict, order: list, next_block_index: int):
    """把聚合后的工具调用按 Anthropic 协议完整输出。"""
    for key in order:
        entry = tool_calls.get(key) or {}
        block_index = next_block_index
        next_block_index += 1
        call_id = entry.get("id") or f"toolu_{uuid.uuid4().hex[:24]}"
        name = entry.get("name") or "tool"
        yield _sse_event("content_block_start", {
            "type": "content_block_start",
            "index": block_index,
            "content_block": {"type": "tool_use", "id": call_id, "name": name, "input": {}},
        })
        yield _sse_event("content_block_delta", {
            "type": "content_block_delta",
            "index": block_index,
            "delta": {
                "type": "input_json_delta",
                "partial_json": _sanitize_streamed_tool_arguments(entry.get("arguments") or ""),
            },
        })
        yield _sse_event("content_block_stop", {
            "type": "content_block_stop",
            "index": block_index,
        })


async def _stream_claude_format(
    openai_stream,
    model: str,
    msg_id: str,
    *,
    api_key,
    channel,
    channel_model,
    request_id: str,
    user_group: str,
    group_ratios,
    pre_amount: float,
    input_token_estimate: int = 0,
):
    """Convert OpenAI SSE stream to Claude SSE stream format.

    完整支持文本与 tool_calls 混排：文本实时下发，工具调用聚合后以
    ``tool_use`` 内容块输出，并按上游 finish_reason 映射 stop_reason。
    """
    total_text = ""
    # 计费用量只认真实 usage；本地估算只用于 message_start 的协议字段，
    # 避免在渠道不返回 usage 时改变既有计费口径。
    usage_state = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }
    protocol_input_tokens = max(0, int(input_token_estimate or 0))
    start_time = time.time()
    # 客户端断连/取消属于正常行为；思考模型的 reasoning_content 也是有效输出
    stream_aborted = False
    has_reasoning_output = False
    stream_error = None
    text_block_index = None
    next_block_index = 0
    tool_calls: dict = {}
    tool_order: list = []
    stop_reason = "end_turn"

    try:
        yield _sse_event("message_start", {
            "type": "message_start",
            "message": {
                "id": msg_id,
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {
                    "input_tokens": protocol_input_tokens,
                    "output_tokens": 0,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 0,
                },
            },
        })

        async for chunk_str in openai_stream:
            # 解析 OpenAI SSE chunk
            if not isinstance(chunk_str, str):
                continue
            for line in chunk_str.strip().split("\n"):
                line = line.strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    chunk = json.loads(data)
                except (json.JSONDecodeError, TypeError, ValueError):
                    continue
                if not isinstance(chunk, dict):
                    continue

                error_payload = chunk.get("error")
                if error_payload:
                    stream_error = (
                        error_payload.get("message")
                        if isinstance(error_payload, dict)
                        else str(error_payload)
                    ) or "上游流式响应异常"
                    break

                usage = chunk.get("usage") or {}
                if usage:
                    _merge_stream_usage(usage, usage_state)

                choices = chunk.get("choices") or []
                choice = choices[0] if choices and isinstance(choices[0], dict) else {}
                delta = choice.get("delta") or {}
                if not isinstance(delta, dict):
                    delta = {}

                text = _delta_text(delta)
                if text:
                    if text_block_index is None:
                        text_block_index = next_block_index
                        next_block_index += 1
                        yield _sse_event("content_block_start", {
                            "type": "content_block_start",
                            "index": text_block_index,
                            "content_block": {"type": "text", "text": ""},
                        })
                    total_text += text
                    yield _sse_event("content_block_delta", {
                        "type": "content_block_delta",
                        "index": text_block_index,
                        "delta": {"type": "text_delta", "text": text},
                    })

                if delta.get("reasoning_content") or delta.get("reasoning"):
                    # 思考模型正文开始前只发 reasoning_content，说明渠道正常
                    has_reasoning_output = True

                _collect_tool_call_deltas(delta, tool_calls, tool_order)

                finish_reason = choice.get("finish_reason")
                if finish_reason:
                    stop_reason = _STOP_REASON_MAP.get(finish_reason, "end_turn")
            if stream_error:
                break
    except (GeneratorExit, asyncio.CancelledError):
        stream_aborted = True
        raise
    except Exception as error:
        stream_error = concise_model_error(error, "上游流式响应中断")
        logger.warning("[messages] stream failed mid-flight: %s", stream_error)
    finally:
        # 成功/失败/客户端断开都必须释放并发计数，否则 max_concurrency 会
        # 被历史请求永久占满。先释放再结算：结算异常也不能泄漏计数。
        await release_concurrency(channel.id)
        latency = int((time.time() - start_time) * 1000)
        prompt_tokens = usage_state["prompt_tokens"]
        completion_tokens = usage_state["completion_tokens"]
        cache_creation_tokens = usage_state["cache_creation_input_tokens"]
        cache_read_tokens = usage_state["cache_read_input_tokens"]
        if completion_tokens == 0 and total_text:
            completion_tokens = max(1, len(total_text) // 4)

        has_output = bool(total_text.strip() or tool_calls or has_reasoning_output)
        if stream_aborted:
            # 客户端断连/取消属于正常行为，不计渠道失败；
            # 只结算（error 状态会全额退回预扣费）。
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                prompt_tokens, completion_tokens, latency, True,
                status="error",
                error_message="客户端中断",
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
        elif stream_error:
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                prompt_tokens, completion_tokens, latency, True,
                status="error",
                error_message=stream_error,
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
        elif has_output:
            async with async_session() as s:
                await mark_channel_model_runtime_available(s, channel_model)
                await mark_model_runtime_available(s, channel_model.model_name)
                await ChannelRouter.report_success(s, channel)
                await s.commit()
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                prompt_tokens, completion_tokens, latency, True,
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
        else:
            async with async_session() as s:
                await mark_channel_model_runtime_unavailable(s, channel_model, "流式响应内容为空")
                await ChannelRouter.report_failure(
                    s,
                    channel,
                    "流式响应内容为空",
                    count_towards_channel=False,
                )
                await s.commit()
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                prompt_tokens, completion_tokens, latency, True,
                status="error",
                error_message="流式响应内容为空",
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
    if stream_aborted:
        return

    if text_block_index is not None:
        yield _sse_event("content_block_stop", {
            "type": "content_block_stop",
            "index": text_block_index,
        })

    if tool_calls:
        stop_reason = "tool_use"
        for event in _emit_tool_use_blocks(tool_calls, tool_order, next_block_index):
            yield event

    if stream_error:
        yield _error_event(stream_error)
        return

    final_usage = {
        "input_tokens": usage_state["prompt_tokens"] or protocol_input_tokens,
        "output_tokens": usage_state["completion_tokens"] or len(total_text) // 4,
        "cache_creation_input_tokens": usage_state["cache_creation_input_tokens"],
        "cache_read_input_tokens": usage_state["cache_read_input_tokens"],
    }
    yield _sse_event("message_delta", {
        "type": "message_delta",
        "delta": {"stop_reason": stop_reason, "stop_sequence": None},
        "usage": final_usage,
    })
    yield _sse_event("message_stop", {"type": "message_stop"})


async def _stream_native_claude(
    native_stream,
    model: str,
    msg_id: str,
    *,
    api_key,
    channel,
    channel_model,
    request_id: str,
    user_group: str,
    group_ratios,
    pre_amount: float,
):
    """原样转发 Anthropic SSE，同时解析 usage 并结算。"""
    usage_state = {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }
    start_time = time.time()
    stream_aborted = False
    stream_error = None
    error_forwarded = False
    has_output = False

    try:
        async for frame in native_stream:
            if not isinstance(frame, str):
                continue
            for line in frame.splitlines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    event = json.loads(data)
                except (json.JSONDecodeError, TypeError, ValueError):
                    continue
                if not isinstance(event, dict):
                    continue

                event_type = event.get("type")
                if event_type == "message_start":
                    message = event.get("message") or {}
                    usage = message.get("usage") or {}
                    if usage:
                        _merge_stream_usage(usage, usage_state)
                    message["id"] = msg_id
                    message["model"] = model
                    event["message"] = message
                elif event_type == "content_block_start":
                    block = event.get("content_block") or {}
                    if block.get("type") in {"tool_use", "server_tool_use", "web_search_tool_result"}:
                        has_output = True
                elif event_type == "content_block_delta":
                    delta = event.get("delta") or {}
                    delta_type = delta.get("type")
                    if delta_type == "text_delta" and str(delta.get("text") or "").strip():
                        has_output = True
                    elif delta_type == "input_json_delta" and str(delta.get("partial_json") or "").strip():
                        has_output = True
                    elif delta_type == "thinking_delta" and str(delta.get("thinking") or "").strip():
                        has_output = True
                elif event_type == "message_delta":
                    usage = event.get("usage") or {}
                    if usage:
                        _merge_stream_usage(usage, usage_state)
                elif event_type == "error":
                    error_payload = event.get("error") or {}
                    stream_error = (
                        error_payload.get("message")
                        if isinstance(error_payload, dict)
                        else str(error_payload)
                    ) or "上游流式响应异常"

                if event_type:
                    yield f"event: {event_type}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                if event_type == "error":
                    error_forwarded = True
                    break
            if stream_error:
                break
    except (GeneratorExit, asyncio.CancelledError):
        stream_aborted = True
        raise
    except Exception as error:
        stream_error = concise_model_error(error, "上游流式响应中断")
        logger.warning("[messages] native stream failed mid-flight: %s", stream_error)
    finally:
        # 成功/失败/客户端断开都必须释放并发计数，否则 max_concurrency 会
        # 被历史请求永久占满。先释放再结算：结算异常也不能泄漏计数。
        await release_concurrency(channel.id)
        latency = int((time.time() - start_time) * 1000)
        if stream_aborted:
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                usage_state["prompt_tokens"], usage_state["completion_tokens"], latency, True,
                status="error",
                error_message="客户端中断",
                cache_creation_tokens=usage_state["cache_creation_input_tokens"],
                cache_read_tokens=usage_state["cache_read_input_tokens"],
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
        elif stream_error:
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                usage_state["prompt_tokens"], usage_state["completion_tokens"], latency, True,
                status="error",
                error_message=stream_error,
                cache_creation_tokens=usage_state["cache_creation_input_tokens"],
                cache_read_tokens=usage_state["cache_read_input_tokens"],
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
        elif has_output:
            async with async_session() as s:
                await mark_channel_model_runtime_available(s, channel_model)
                await mark_model_runtime_available(s, channel_model.model_name)
                await ChannelRouter.report_success(s, channel)
                await s.commit()
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                usage_state["prompt_tokens"], usage_state["completion_tokens"], latency, True,
                cache_creation_tokens=usage_state["cache_creation_input_tokens"],
                cache_read_tokens=usage_state["cache_read_input_tokens"],
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
        else:
            async with async_session() as s:
                await mark_channel_model_runtime_unavailable(s, channel_model, "流式响应内容为空")
                await ChannelRouter.report_failure(
                    s,
                    channel,
                    "流式响应内容为空",
                    count_towards_channel=False,
                )
                await s.commit()
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                usage_state["prompt_tokens"], usage_state["completion_tokens"], latency, True,
                status="error",
                error_message="流式响应内容为空",
                cache_creation_tokens=usage_state["cache_creation_input_tokens"],
                cache_read_tokens=usage_state["cache_read_input_tokens"],
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )

    if stream_aborted:
        return
    if stream_error and not error_forwarded:
        yield _error_event(stream_error)


_MEDIA_PART_TYPES = {"image_url", "input_image", "file"}
_MEDIA_OMITTED_NOTE = (
    "[image/file omitted: the selected upstream channel does not support "
    "image or document input; answer based on the text and tool results]"
)


def _request_has_media(body: dict) -> bool:
    for message in body.get("messages") or []:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if isinstance(content, list) and any(
            isinstance(part, dict) and part.get("type") in _MEDIA_PART_TYPES
            for part in content
        ):
            return True
    return False


def _strip_media_parts(body: dict) -> dict | None:
    """去掉图片/PDF 内容块，返回可重试的请求体；没有媒体时返回 None。"""
    stripped = copy.deepcopy(body)
    changed = False
    for message in stripped.get("messages") or []:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        has_media = any(
            isinstance(part, dict) and part.get("type") in _MEDIA_PART_TYPES
            for part in content
        )
        if not has_media:
            continue
        changed = True
        kept = [
            part for part in content
            if not (isinstance(part, dict) and part.get("type") in _MEDIA_PART_TYPES)
        ]
        kept.append({"type": "text", "text": _MEDIA_OMITTED_NOTE})
        message["content"] = kept
    return stripped if changed else None


def _is_media_content_rejection(error: Exception) -> bool:
    """上游以 content.type/多模态不支持为由拒绝请求（400/415/422）。"""
    if not isinstance(error, httpx.HTTPStatusError) or error.response is None:
        return False
    if error.response.status_code not in {400, 413, 415, 422}:
        return False
    try:
        text = error.response.text or ""
    except Exception:
        return False
    lowered = text.lower()
    if "content.type" in lowered or "content type" in lowered:
        return True
    negative_markers = (
        "not support", "unsupported", "invalid", "illegal",
        "不支持", "非法", "无法", "参数错误",
    )
    media_markers = ("image", "vision", "multimodal", "file", "图片", "多模态", "文件")
    return any(marker in lowered or marker in text for marker in media_markers) and any(
        marker in lowered or marker in text for marker in negative_markers
    )


async def _prepare_chat_stream_with_media_fallback(provider, candidate_bodies, channel):
    last_error = None
    for index, candidate in enumerate(candidate_bodies):
        try:
            return await _prepare_chat_stream(provider, candidate)
        except Exception as error:
            if index == 0 and len(candidate_bodies) > 1 and _is_media_content_rejection(error):
                last_error = error
                logger.warning(
                    "[messages] channel %s rejected media content; retrying without images/documents",
                    getattr(channel, "name", getattr(channel, "id", "?")),
                )
                continue
            raise
    if last_error is not None:
        raise last_error
    raise RuntimeError("媒体降级重试失败")


async def _chat_completions_with_media_fallback(provider, candidate_bodies, channel):
    last_error = None
    for index, candidate in enumerate(candidate_bodies):
        try:
            return await provider.chat_completions(candidate)
        except Exception as error:
            if index == 0 and len(candidate_bodies) > 1 and _is_media_content_rejection(error):
                last_error = error
                logger.warning(
                    "[messages] channel %s rejected media content; retrying without images/documents",
                    getattr(channel, "name", getattr(channel, "id", "?")),
                )
                continue
            raise
    if last_error is not None:
        raise last_error
    raise RuntimeError("媒体降级重试失败")


def _check_model_allowed(api_key, model_name: str) -> bool:
    if not api_key.allowed_models:
        return True
    allowed = api_key.allowed_models
    if isinstance(allowed, dict):
        allowed = allowed.get("models", [])
    return model_name in allowed


@router.post("/messages")
async def create_message(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Claude 原生 /v1/messages 端点"""
    try:
        body = await request.json()
    except Exception:
        return _anthropic_error(400, "请求体不是合法 JSON")
    if not isinstance(body, dict):
        return _anthropic_error(400, "请求体必须是 JSON 对象")

    model_name = body.get("model", "")
    is_stream = bool(body.get("stream", False))

    if not model_name:
        return _anthropic_error(400, "model is required")

    # 检查模型白名单
    if not _check_model_allowed(api_key, model_name):
        return _anthropic_error(403, f"Model {model_name} not allowed", "permission_error")

    # 组织模型可见性检查
    await ensure_model_visible(api_key, model_name)

    # 频率限制。0 = 不限（与 /v1/chat/completions 语义一致）；此前这里用
    # `rate_limit or 20`，把“不限”的 Key 在 /v1/messages 上硬限成 20 RPM，
    # agent 连续工具调用时会被 429 打断。
    allowed = await check_rate_limit(f"key:{api_key.id}", int(api_key.rate_limit or 0))
    if not allowed:
        return _anthropic_error(
            429,
            "请求过于频繁，请稍后重试",
            headers={"Retry-After": "60"},
        )

    if api_key.org_id:
        org_allowed = await check_rate_limit(f"org:{api_key.org_id}", api_key.organization.rate_limit)
        if not org_allowed:
            return _anthropic_error(
                429,
                "组织请求频率超限",
                headers={"Retry-After": "60"},
            )

    # 转为 OpenAI 格式。保留一份原始转换结果，每次渠道重试都从它复制，
    # 避免上一个渠道的 SKU 固定参数污染下一个渠道。
    base_openai_body = _claude_to_openai(body)
    request_id = get_request_id(request)
    input_token_estimate = _estimate_anthropic_input_tokens(body)

    # 预扣费
    estimated_output = body.get("max_tokens", 4096)
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    pre_info = None
    pre_amount = 0.0

    failed_channels = []
    last_error = None
    failure_reasons: list[str] = []
    for attempt in range(MAX_RETRY):
        result = await ChannelRouter.select_channel(db, model_name, exclude_channel_ids=failed_channels)
        if not result:
            await mark_model_all_channels_unavailable(db, model_name, last_error or "所有渠道均不可用")
            message = model_recheck_guidance(model_name, last_error)
            if pre_amount > 0:
                await refund_consumption(api_key, pre_amount, request_id=request_id)
            if attempt > 0:
                return _anthropic_error(503, message)
            return _anthropic_error(404, message)

        channel, channel_model = result
        provider = get_provider(channel, channel_model)
        # 渠道默认 30s 对长上下文/思考模型太短，流式中途 ReadTimeout 会
        # 直接掐断 SSE；与 chat 接口保持 120s 下限。
        provider.timeout = httpx.Timeout(_messages_upstream_timeout(channel), connect=10.0)
        openai_body = copy.deepcopy(base_openai_body)
        openai_body["model"] = channel_model.upstream_model
        apply_sku_fixed_parameters(openai_body, channel_model)

        # 获取分组倍率
        group_ratios = None
        _pm = getattr(channel_model, "published_model", None)
        if _pm:
            group_ratios = _pm.group_ratios
        if pre_info is None and charge_mode != "free":
            try:
                pre_info = await pre_consume(
                    api_key,
                    channel_model,
                    estimated_output_tokens=max(1, int(estimated_output or 4096)),
                    user_group=user_group,
                    group_ratios=group_ratios,
                    request_id=request_id,
                )
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)

        start_time = time.time()
        # 部分 OpenAI 兼容渠道只接受 text 内容块。带图/PDF 的请求先按原样
        # 发送，被上游以 content.type 拒绝时自动降级去掉媒体再试一次同一
        # 渠道，避免 Claude Code 的截图类工具结果把整轮请求打挂。
        candidate_bodies = [openai_body]
        if _request_has_media(openai_body):
            stripped_body = _strip_media_parts(openai_body)
            if stripped_body is not None:
                candidate_bodies.append(stripped_body)
        try:
            if is_stream:
                msg_id = f"msg_{uuid.uuid4().hex[:24]}"
                native_body = copy.deepcopy(body)
                native_body["model"] = channel_model.upstream_model
                native_stream = await _open_native_messages_stream(provider, channel, native_body)
                if native_stream is not None:
                    first_frame, iterator = native_stream
                    return StreamingResponse(
                        _stream_native_claude(
                            _iter_buffered_stream([first_frame], iterator),
                            model_name,
                            msg_id,
                            api_key=api_key,
                            channel=channel,
                            channel_model=channel_model,
                            request_id=request_id,
                            user_group=user_group,
                            group_ratios=group_ratios,
                            pre_amount=pre_amount,
                        ),
                        media_type="text/event-stream",
                        headers={
                            "Cache-Control": "no-cache",
                            "X-Request-Id": request_id,
                            "X-Accel-Buffering": "no",
                        },
                    )

                buffered_chunks, stream_iterator = await _prepare_chat_stream_with_media_fallback(
                    provider, candidate_bodies, channel,
                )
                stream = _iter_buffered_stream(buffered_chunks, stream_iterator)
                return StreamingResponse(
                    _stream_claude_format(
                        stream,
                        model_name,
                        msg_id,
                        api_key=api_key,
                        channel=channel,
                        channel_model=channel_model,
                        request_id=request_id,
                        user_group=user_group,
                        group_ratios=group_ratios,
                        pre_amount=pre_amount,
                        input_token_estimate=input_token_estimate,
                    ),
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "X-Request-Id": request_id,
                        "X-Accel-Buffering": "no",
                    },
                )
            else:
                try:
                    native_body = copy.deepcopy(body)
                    native_body["model"] = channel_model.upstream_model
                    resp = await _call_native_messages_if_available(provider, native_body)
                    use_native_response = resp is not None
                    if use_native_response:
                        if not _claude_message_has_output(resp):
                            await mark_channel_model_runtime_unavailable(db, channel_model, "响应内容为空")
                            raise ValueError("响应内容为空")
                    else:
                        resp = await _chat_completions_with_media_fallback(
                            provider, candidate_bodies, channel,
                        )
                        if not has_non_empty_chat_output(resp):
                            await mark_channel_model_runtime_unavailable(db, channel_model, "响应内容为空")
                            raise ValueError("响应内容为空")
                    await mark_channel_model_runtime_available(db, channel_model)
                    await mark_model_runtime_available(db, model_name)
                    latency = int((time.time() - start_time) * 1000)

                    usage = normalize_token_usage(resp.get("usage", {}))
                    prompt_tokens = usage["prompt_tokens"]
                    completion_tokens = usage["completion_tokens"]
                    cache_creation = usage["cache_creation_input_tokens"]
                    cache_read = usage["cache_read_input_tokens"]

                    await sync_record_and_settle(
                        api_key, channel_model, request_id, "messages",
                        prompt_tokens, completion_tokens, latency, False,
                        cache_creation_tokens=cache_creation,
                        cache_read_tokens=cache_read,
                        user_group=user_group,
                        group_ratios=group_ratios,
                        pre_amount=pre_amount,
                    )

                    if use_native_response:
                        public_resp = copy.deepcopy(resp)
                        public_resp["model"] = model_name
                        return public_resp
                    return _openai_to_claude(resp, model_name)
                finally:
                    await release_concurrency(channel.id)

        except Exception as e:
            if is_stream:
                # 流式响应在返回 StreamingResponse 之前失败（连接/首包失败），
                # 没有生成器负责释放并发计数；响应已返回时由生成器释放。
                await release_concurrency(channel.id)
            failed_channels.append(channel.id)
            public_error = concise_model_error(e, "消息接口调用失败")
            last_error = public_error
            failure_reasons.append(public_error)
            await mark_channel_model_runtime_unavailable(db, channel_model, public_error)
            await ChannelRouter.report_failure(
                db,
                channel,
                error=public_error,
                count_towards_channel=public_error not in {
                    "响应内容为空",
                    "流式响应内容为空",
                },
            )
            await sync_record_and_settle(
                api_key, channel_model, request_id, "messages",
                0, 0, int((time.time() - start_time) * 1000), is_stream,
                status="error", error_message=public_error,
                user_group=user_group,
                group_ratios=group_ratios,
            )
            logger.warning(f"[messages] Channel {channel.name} failed: {public_error}")
            if attempt >= MAX_RETRY - 1:
                primary_error = pick_primary_failure_reason(failure_reasons, last_error)
                if is_request_payload_error(primary_error):
                    if pre_amount > 0:
                        await refund_consumption(api_key, pre_amount, request_id=request_id)
                    return _anthropic_error(
                        400,
                        f"请求无法被上游接受（请求内容问题，非模型故障）：{primary_error}",
                    )
                if pre_amount > 0:
                    await refund_consumption(api_key, pre_amount, request_id=request_id)
                await mark_model_all_channels_unavailable(db, model_name, primary_error or "所有渠道均不可用")
                return _anthropic_error(502, model_recheck_guidance(model_name, primary_error))

        except BaseException:
            # 流式建连阶段被取消（CancelledError 不是 Exception 子类）时，
            # 生成器尚未创建，必须在这里释放并发计数。
            if is_stream:
                await release_concurrency(channel.id)
            raise

    primary_error = pick_primary_failure_reason(failure_reasons, last_error)
    if is_request_payload_error(primary_error):
        if pre_amount > 0:
            await refund_consumption(api_key, pre_amount, request_id=request_id)
        return _anthropic_error(
            400,
            f"请求无法被上游接受（请求内容问题，非模型故障）：{primary_error}",
        )
    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    await mark_model_all_channels_unavailable(db, model_name, primary_error or "所有渠道均不可用")
    return _anthropic_error(503, model_recheck_guidance(model_name, primary_error))


@router.post("/messages/count_tokens")
async def count_message_tokens(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
):
    """Anthropic ``/v1/messages/count_tokens`` 兼容端点。

    Claude Code / Anthropic SDK 用它估算上下文占用。这里返回本地估算值，
    不触发上游调用、不计费。
    """
    try:
        body = await request.json()
    except Exception:
        return _anthropic_error(400, "请求体不是合法 JSON")
    if not isinstance(body, dict):
        return _anthropic_error(400, "请求体必须是 JSON 对象")
    model_name = body.get("model", "")
    if not model_name:
        return _anthropic_error(400, "model is required")
    if not _check_model_allowed(api_key, model_name):
        return _anthropic_error(403, f"Model {model_name} not allowed", "permission_error")

    # 组织模型可见性检查
    await ensure_model_visible(api_key, model_name)
    return {"input_tokens": _estimate_anthropic_input_tokens(body)}
