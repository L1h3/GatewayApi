import json
import logging
import uuid
from typing import AsyncIterator

import httpx

from app.providers.base import ProviderAdapter


logger = logging.getLogger(__name__)


class GoogleGeminiProvider(ProviderAdapter):
    """Google Gemini 原生 API 适配器

    将 OpenAI 格式请求转换为 Gemini generateContent / streamGenerateContent 格式
    base_url 示例: https://generativelanguage.googleapis.com/v1beta
    api_key: Google API Key
    """

    def _get_headers(self) -> dict:
        return {"Content-Type": "application/json"}

    def _get_url(self, stream: bool = False) -> str:
        model = self.channel_model.upstream_model
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"{self.base_url}/models/{model}:{action}&key={self.api_key}"

    def _openai_to_gemini(self, body: dict) -> dict:
        """将 OpenAI messages 转换为 Gemini contents"""
        messages = body.get("messages", [])
        system_parts = []
        contents = []

        for msg in messages:
            role = msg["role"]
            content = msg["content"]

            if role == "system":
                system_parts.append(content)
                continue

            gemini_role = "model" if role == "assistant" else "user"

            # 处理多模态内容
            if isinstance(content, list):
                parts = []
                for item in content:
                    if item.get("type") == "text":
                        parts.append({"text": item["text"]})
                    elif item.get("type") == "image_url":
                        url = item["image_url"]["url"]
                        if url.startswith("data:"):
                            mime, _, b64 = url.partition(";base64,")
                            mime = mime.replace("data:", "")
                            parts.append({"inline_data": {"mime_type": mime, "data": b64}})
                contents.append({"role": gemini_role, "parts": parts})
            else:
                contents.append({"role": gemini_role, "parts": [{"text": content}]})

        result = {"contents": contents}

        if system_parts:
            result["systemInstruction"] = {
                "parts": [{"text": "\n\n".join(system_parts)}]
            }

        # 生成配置
        gen_config = {}
        if body.get("max_tokens"):
            gen_config["maxOutputTokens"] = body["max_tokens"]
        if body.get("temperature") is not None:
            gen_config["temperature"] = body["temperature"]
        if body.get("top_p") is not None:
            gen_config["topP"] = body["top_p"]
        if body.get("stop"):
            stops = body["stop"] if isinstance(body["stop"], list) else [body["stop"]]
            gen_config["stopSequences"] = stops

        if gen_config:
            result["generationConfig"] = gen_config

        return result

    def _gemini_to_openai(self, resp: dict) -> dict:
        """将 Gemini 响应转换为 OpenAI 格式"""
        candidates = resp.get("candidates", [{}])
        candidate = candidates[0] if candidates else {}
        parts = candidate.get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts)

        finish_reason_map = {
            "STOP": "stop",
            "MAX_TOKENS": "length",
            "SAFETY": "content_filter",
        }
        raw_reason = candidate.get("finishReason", "STOP")
        finish_reason = finish_reason_map.get(raw_reason, "stop")

        usage_meta = resp.get("usageMetadata", {})

        return {
            "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
            "object": "chat.completion",
            "created": 0,
            "model": self.channel_model.model_name,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": finish_reason,
            }],
            "usage": {
                "prompt_tokens": usage_meta.get("promptTokenCount", 0),
                "completion_tokens": usage_meta.get("candidatesTokenCount", 0),
                "total_tokens": usage_meta.get("totalTokenCount", 0),
            },
        }

    async def chat_completions(self, body: dict) -> dict:
        gemini_body = self._openai_to_gemini(body)
        url = self._get_url(stream=False)

        client = await self._get_client()
        resp = await client.post(url, headers=self._get_headers(), json=gemini_body, timeout=self.timeout)
        resp.raise_for_status()
        return self._gemini_to_openai(resp.json())

    async def chat_completions_stream(self, body: dict) -> AsyncIterator[str]:
        gemini_body = self._openai_to_gemini(body)
        url = self._get_url(stream=True)
        chat_id = f"chatcmpl-{uuid.uuid4().hex[:24]}"

        client = await self._get_client()
        async with client.stream("POST", url, headers=self._get_headers(), json=gemini_body, timeout=self.timeout) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue

                    candidates = event.get("candidates", [{}])
                    candidate = candidates[0] if candidates else {}
                    parts = candidate.get("content", {}).get("parts", [])
                    text = "".join(p.get("text", "") for p in parts)

                    finish_reason = None
                    if candidate.get("finishReason") and candidate["finishReason"] != "FINISH_REASON_UNSPECIFIED":
                        fr_map = {"STOP": "stop", "MAX_TOKENS": "length", "SAFETY": "content_filter"}
                        finish_reason = fr_map.get(candidate["finishReason"], "stop")

                    chunk = {
                        "id": chat_id,
                        "object": "chat.completion.chunk",
                        "model": self.channel_model.model_name,
                        "choices": [{
                            "index": 0,
                            "delta": {"content": text} if text else {},
                            "finish_reason": finish_reason,
                        }],
                    }

                    # 附带 usage
                    usage_meta = event.get("usageMetadata")
                    if usage_meta:
                        chunk["usage"] = {
                            "prompt_tokens": usage_meta.get("promptTokenCount", 0),
                            "completion_tokens": usage_meta.get("candidatesTokenCount", 0),
                            "total_tokens": usage_meta.get("totalTokenCount", 0),
                        }

                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"

                    if finish_reason:
                        yield "data: [DONE]\n\n"

    async def embeddings(self, body: dict) -> dict:
        """Gemini embeddings - embedContent API"""
        model = self.channel_model.upstream_model
        url = f"{self.base_url}/models/{model}:embedContent?key={self.api_key}"
        count_url = f"{self.base_url}/models/{model}:countTokens?key={self.api_key}"

        input_text = body.get("input", "")
        if isinstance(input_text, list):
            input_text = input_text[0] if input_text else ""

        content = {"parts": [{"text": input_text}]}
        gemini_body = {
            "model": f"models/{model}",
            "content": content,
        }
        count_body = {
            "contents": [content],
        }

        client = await self._get_client()
        prompt_tokens = 0
        try:
            count_resp = await client.post(count_url, headers=self._get_headers(), json=count_body, timeout=self.timeout)
            count_resp.raise_for_status()
            prompt_tokens = int(count_resp.json().get("totalTokens", 0) or 0)
        except Exception as exc:
            # countTokens 不可用时回退到 0，避免影响主请求成功
            logger.warning(
                "Gemini countTokens failed for embeddings: channel=%s model=%s upstream_model=%s error=%s",
                self.channel.name,
                self.channel_model.model_name,
                model,
                str(exc)[:300],
            )
            prompt_tokens = 0

        resp = await client.post(url, headers=self._get_headers(), json=gemini_body, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()

        values = data.get("embedding", {}).get("values", [])
        return {
            "object": "list",
            "data": [{"object": "embedding", "index": 0, "embedding": values}],
            "model": self.channel_model.model_name,
            "usage": {"prompt_tokens": prompt_tokens, "total_tokens": prompt_tokens},
        }
