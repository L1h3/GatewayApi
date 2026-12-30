import json
import uuid
import copy
from typing import AsyncIterator

import httpx

from app.core.token_usage import normalize_token_usage
from app.providers.base import ProviderAdapter

_FINISH_REASON_MAP = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "tool_use": "tool_calls",
    "refusal": "content_filter",
}


class AnthropicProvider(ProviderAdapter):
    """Anthropic Claude 适配器 - 在 OpenAI 与 Anthropic 两种格式之间转换"""

    def _get_headers(self) -> dict:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    # ------------------------------------------------------------------
    # OpenAI -> Anthropic（请求侧）
    # ------------------------------------------------------------------
    @staticmethod
    def _data_url_to_image_block(url: str | None) -> dict | None:
        if not isinstance(url, str) or not url:
            return None
        if url.startswith("data:"):
            header, _, data = url.partition(",")
            media_type = "image/png"
            if header.startswith("data:") and ";base64" in header:
                media_type = header[5:].split(";", 1)[0] or media_type
            if data:
                return {
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": data},
                }
            return None
        return {"type": "image", "source": {"type": "url", "url": url}}

    @staticmethod
    def _data_url_to_document_block(url: str | None) -> dict | None:
        if not isinstance(url, str) or not url.startswith("data:"):
            return None
        header, _, data = url.partition(",")
        media_type = "application/pdf"
        if header.startswith("data:") and ";base64" in header:
            media_type = header[5:].split(";", 1)[0] or media_type
        if not data:
            return None
        return {
            "type": "document",
            "source": {"type": "base64", "media_type": media_type, "data": data},
        }

    def _openai_content_to_anthropic(self, content):
        if content is None:
            return ""
        if isinstance(content, str):
            return content
        if not isinstance(content, list):
            return str(content)

        blocks = []
        for part in content:
            if isinstance(part, str):
                blocks.append({"type": "text", "text": part})
                continue
            if not isinstance(part, dict):
                continue
            part_type = part.get("type")
            if part_type == "text":
                block = {"type": "text", "text": part.get("text") or ""}
                if "cache_control" in part:
                    block["cache_control"] = copy.deepcopy(part["cache_control"])
                blocks.append(block)
            elif part_type == "image_url":
                image_url = part.get("image_url")
                if isinstance(image_url, dict):
                    image_url = image_url.get("url")
                block = self._data_url_to_image_block(image_url)
                if block:
                    blocks.append(block)
            elif part_type == "input_image":
                block = self._data_url_to_image_block(part.get("image_url"))
                if block:
                    blocks.append(block)
            elif part_type == "file":
                file_obj = part.get("file") or {}
                data_url = file_obj.get("file_data") if isinstance(file_obj, dict) else None
                block = self._data_url_to_document_block(data_url)
                if block:
                    blocks.append(block)
            elif part_type in {"image", "document", "tool_use", "tool_result"}:
                # 已经是 Anthropic 结构，直接透传（兼容其他客户端）。
                blocks.append(copy.deepcopy(part))
            else:
                text = part.get("text")
                if isinstance(text, str):
                    blocks.append({"type": "text", "text": text})
        return blocks if blocks else ""

    @staticmethod
    def _openai_tool_result_content(content):
        if isinstance(content, list):
            blocks = []
            for item in content:
                if isinstance(item, str):
                    blocks.append({"type": "text", "text": item})
                elif isinstance(item, dict) and item.get("type") == "text":
                    blocks.append({"type": "text", "text": item.get("text") or ""})
                elif isinstance(item, dict):
                    blocks.append(copy.deepcopy(item))
            return blocks or ""
        return str(content or "")

    def _openai_to_anthropic(self, body: dict) -> dict:
        """将 OpenAI 请求格式转换为 Anthropic 格式（含工具/图片）。"""
        messages = body.get("messages", []) or []
        system_parts = []
        converted = []
        pending_tool_results = []

        def flush_tool_results():
            if pending_tool_results:
                converted.append({"role": "user", "content": list(pending_tool_results)})
                pending_tool_results.clear()

        for msg in messages:
            if not isinstance(msg, dict):
                continue
            role = msg.get("role")
            if role == "system":
                system_parts.append(copy.deepcopy(msg.get("content")))
                continue

            if role == "tool":
                pending_tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": msg.get("tool_call_id") or "",
                    "content": self._openai_tool_result_content(msg.get("content")),
                })
                continue

            tool_calls = msg.get("tool_calls") or []
            if role == "assistant" and tool_calls:
                flush_tool_results()
                blocks = []
                content = self._openai_content_to_anthropic(msg.get("content"))
                if isinstance(content, list):
                    blocks.extend(content)
                elif content:
                    blocks.append({"type": "text", "text": str(content)})
                for tool_call in tool_calls:
                    if not isinstance(tool_call, dict):
                        continue
                    function = tool_call.get("function") or {}
                    raw_arguments = function.get("arguments")
                    if isinstance(raw_arguments, str):
                        try:
                            input_obj = json.loads(raw_arguments)
                        except (TypeError, ValueError, json.JSONDecodeError):
                            input_obj = {}
                    elif isinstance(raw_arguments, dict):
                        input_obj = raw_arguments
                    else:
                        input_obj = {}
                    blocks.append({
                        "type": "tool_use",
                        "id": tool_call.get("id") or f"toolu_{uuid.uuid4().hex[:24]}",
                        "name": function.get("name") or "tool",
                        "input": input_obj if isinstance(input_obj, dict) else {"value": input_obj},
                    })
                converted.append({"role": "assistant", "content": blocks or ""})
                continue

            content = self._openai_content_to_anthropic(msg.get("content"))
            if pending_tool_results:
                if role == "user":
                    merged = list(pending_tool_results)
                    if isinstance(content, list):
                        merged.extend(content)
                    elif content:
                        merged.append({"type": "text", "text": str(content)})
                    converted.append({"role": "user", "content": merged})
                    pending_tool_results.clear()
                    continue
                flush_tool_results()
            converted.append({
                "role": role if role in {"user", "assistant"} else "user",
                "content": content,
            })

        flush_tool_results()

        result = {
            "model": self.channel_model.upstream_model,
            "messages": converted,
            "max_tokens": body.get("max_tokens", 4096),
        }

        if system_parts:
            if len(system_parts) == 1 and isinstance(system_parts[0], list):
                result["system"] = system_parts[0]
            elif all(isinstance(part, str) for part in system_parts):
                result["system"] = "\n\n".join(system_parts)
            else:
                blocks = []
                for part in system_parts:
                    if isinstance(part, list):
                        blocks.extend(part)
                    elif isinstance(part, str):
                        blocks.append({"type": "text", "text": part})
                result["system"] = blocks

        if body.get("temperature") is not None:
            result["temperature"] = body["temperature"]
        if body.get("top_p") is not None:
            result["top_p"] = body["top_p"]
        if body.get("stop"):
            result["stop_sequences"] = body["stop"] if isinstance(body["stop"], list) else [body["stop"]]
        if body.get("cache_control"):
            result["cache_control"] = copy.deepcopy(body["cache_control"])

        if body.get("tools"):
            tools = []
            for tool in body["tools"]:
                if not isinstance(tool, dict):
                    continue
                if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
                    function = tool["function"]
                    tools.append({
                        "name": function.get("name") or "tool",
                        "description": function.get("description") or "",
                        "input_schema": copy.deepcopy(function.get("parameters") or {
                            "type": "object",
                            "properties": {},
                        }),
                    })
                elif tool.get("name"):
                    tools.append(copy.deepcopy(tool))
            if tools:
                result["tools"] = tools

        if body.get("tool_choice") is not None and result.get("tools"):
            choice = body["tool_choice"]
            if isinstance(choice, str):
                result["tool_choice"] = {
                    "auto": {"type": "auto"},
                    "required": {"type": "any"},
                    "none": {"type": "none"},
                }.get(choice, {"type": choice})
            elif isinstance(choice, dict):
                if choice.get("type") == "function":
                    name = (choice.get("function") or {}).get("name")
                    if name:
                        result["tool_choice"] = {"type": "tool", "name": name}
                elif choice.get("type") in {"auto", "any", "none", "tool"}:
                    result["tool_choice"] = copy.deepcopy(choice)

        return result

    # ------------------------------------------------------------------
    # Anthropic -> OpenAI（响应侧）
    # ------------------------------------------------------------------
    def _anthropic_to_openai(self, resp: dict) -> dict:
        """将 Anthropic 响应转换为 OpenAI 格式（含 tool_calls）。"""
        text_parts = []
        reasoning_parts = []
        tool_calls = []
        for block in resp.get("content", []) or []:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type == "text":
                text_parts.append(str(block.get("text") or ""))
            elif block_type == "thinking":
                thinking = block.get("thinking")
                if isinstance(thinking, str) and thinking:
                    reasoning_parts.append(thinking)
            elif block_type == "tool_use":
                tool_calls.append({
                    "id": block.get("id") or f"call_{uuid.uuid4().hex[:24]}",
                    "type": "function",
                    "function": {
                        "name": block.get("name") or "tool",
                        "arguments": json.dumps(block.get("input") or {}, ensure_ascii=False),
                    },
                })

        message = {"role": "assistant", "content": "".join(text_parts) or None}
        if reasoning_parts:
            message["reasoning_content"] = "".join(reasoning_parts)
        if tool_calls:
            message["tool_calls"] = tool_calls

        stop_reason = resp.get("stop_reason")
        finish_reason = _FINISH_REASON_MAP.get(stop_reason, "stop")
        if tool_calls:
            finish_reason = "tool_calls"

        usage = normalize_token_usage(resp.get("usage", {}))

        return {
            "id": f"chatcmpl-{resp.get('id', uuid.uuid4().hex[:24])}",
            "object": "chat.completion",
            "created": 0,
            "model": self.channel_model.model_name,
            "choices": [{
                "index": 0,
                "message": message,
                "finish_reason": finish_reason,
            }],
            "usage": usage,
        }

    async def chat_completions(self, body: dict) -> dict:
        anthropic_body = self._openai_to_anthropic(body)
        anthropic_body.pop("stream", None)
        anthropic_body["stream"] = False

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/messages",
            headers=self._get_headers(),
            json=anthropic_body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return self._anthropic_to_openai(resp.json())

    async def anthropic_messages(self, body: dict) -> dict:
        body = copy.deepcopy(body)
        body["model"] = self.channel_model.upstream_model
        body.pop("stream", None)
        body["stream"] = False

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/messages",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def chat_completions_stream(self, body: dict) -> AsyncIterator[str]:
        anthropic_body = self._openai_to_anthropic(body)
        anthropic_body["stream"] = True

        chat_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"
        usage_state = normalize_token_usage({})
        tool_block_indices: dict[int, int] = {}
        next_tool_index = 0
        finish_reason = "stop"
        saw_tool_use = False

        def chunk_payload(delta: dict, finish=None) -> str:
            chunk = {
                "id": chat_id,
                "object": "chat.completion.chunk",
                "model": self.channel_model.model_name,
                "choices": [{
                    "index": 0,
                    "delta": delta,
                    "finish_reason": finish,
                }],
            }
            return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"

        client = await self._get_client()
        async with client.stream(
            "POST",
            f"{self.base_url}/messages",
            headers=self._get_headers(),
            json=anthropic_body,
            timeout=self.timeout,
        ) as resp:
            if resp.status_code >= 400:
                await resp.aread()
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if not data:
                    continue
                try:
                    event = json.loads(data)
                except (json.JSONDecodeError, TypeError, ValueError):
                    continue
                if not isinstance(event, dict):
                    continue

                event_type = event.get("type")
                event_usage = None
                if event_type == "message_start":
                    event_usage = (event.get("message") or {}).get("usage")
                elif event_type in {"message_delta", "message_stop"}:
                    event_usage = event.get("usage")
                if event_usage:
                    usage_state = normalize_token_usage(event_usage, usage_state)

                if event_type == "content_block_start":
                    block = event.get("content_block") or {}
                    if block.get("type") == "tool_use":
                        tool_index = next_tool_index
                        next_tool_index += 1
                        tool_block_indices[event.get("index", 0)] = tool_index
                        saw_tool_use = True
                        yield chunk_payload({
                            "tool_calls": [{
                                "index": tool_index,
                                "id": block.get("id") or f"call_{uuid.uuid4().hex[:24]}",
                                "type": "function",
                                "function": {
                                    "name": block.get("name") or "tool",
                                    "arguments": "",
                                },
                            }],
                        })
                elif event_type == "content_block_delta":
                    delta = event.get("delta") or {}
                    delta_type = delta.get("type")
                    if delta_type == "text_delta":
                        yield chunk_payload({"content": delta.get("text") or ""})
                    elif delta_type == "thinking_delta":
                        thinking = delta.get("thinking") or ""
                        if thinking:
                            yield chunk_payload({"reasoning_content": thinking})
                    elif delta_type == "input_json_delta":
                        tool_index = tool_block_indices.get(event.get("index", 0))
                        if tool_index is None:
                            tool_index = next_tool_index
                            tool_block_indices[event.get("index", 0)] = tool_index
                            next_tool_index += 1
                        yield chunk_payload({
                            "tool_calls": [{
                                "index": tool_index,
                                "function": {"arguments": delta.get("partial_json") or ""},
                            }],
                        })
                elif event_type == "message_delta":
                    delta = event.get("delta") or {}
                    finish_reason = _FINISH_REASON_MAP.get(delta.get("stop_reason"), "stop")
                elif event_type == "error":
                    error_payload = event.get("error") or {}
                    message = (
                        error_payload.get("message")
                        if isinstance(error_payload, dict)
                        else str(error_payload)
                    ) or "upstream stream error"
                    yield f"data: {json.dumps({'error': {'message': message}}, ensure_ascii=False)}\n\n"
                    yield "data: [DONE]\n\n"
                    return
                elif event_type == "message_stop":
                    if saw_tool_use:
                        finish_reason = "tool_calls"
                    usage_chunk = {
                        "id": chat_id,
                        "object": "chat.completion.chunk",
                        "model": self.channel_model.model_name,
                        "choices": [],
                        "usage": usage_state,
                    }
                    yield f"data: {json.dumps(usage_chunk, ensure_ascii=False)}\n\n"
                    yield chunk_payload({}, finish=finish_reason)
                    yield "data: [DONE]\n\n"
                    return

            # 上游没发 message_stop：补一个收口，避免客户端悬挂。
            if saw_tool_use:
                finish_reason = "tool_calls"
            usage_chunk = {
                "id": chat_id,
                "object": "chat.completion.chunk",
                "model": self.channel_model.model_name,
                "choices": [],
                "usage": usage_state,
            }
            yield f"data: {json.dumps(usage_chunk, ensure_ascii=False)}\n\n"
            yield chunk_payload({}, finish=finish_reason)
            yield "data: [DONE]\n\n"

    async def embeddings(self, body: dict) -> dict:
        raise httpx.HTTPStatusError(
            "Anthropic does not support embeddings",
            request=httpx.Request("POST", ""),
            response=httpx.Response(400),
        )
