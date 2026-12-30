import json
import re
import time
import copy
import logging
from typing import AsyncIterator

import httpx

from app.core.model_protocols import is_dmx_seedream_image_model
from app.providers.base import ProviderAdapter


def _coerce_bool(value, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in {"0", "false", "no", "off"}
    return bool(value)


def _seedream_image_size(value) -> str:
    raw = str(value or "").strip()
    upper = raw.upper()
    if upper in {"2K", "3K", "4K"}:
        return upper
    match = re.fullmatch(r"(\d+)[x*](\d+)", raw.lower())
    if match:
        width = int(match.group(1))
        height = int(match.group(2))
        ratio = width / height if height else 0
        if 3_686_400 <= width * height <= 16_777_216 and 1 / 16 <= ratio <= 16:
            return f"{width}x{height}"
    return "2K"


def _extract_markdown_image_urls(text: str) -> list[str]:
    urls = re.findall(r"!\[[^\]]*\]\((https?://[^)\s]+)\)", text or "")
    if urls:
        return urls
    return re.findall(r"https?://[^\s)]+", text or "")


class OpenAIProvider(ProviderAdapter):
    """OpenAI 兼容格式供应商适配器

    适用于: OpenAI, DeepSeek, 智谱, 通义千问, vLLM, Ollama, 以及任何 OpenAI 兼容 API
    """

    async def chat_completions(self, body: dict) -> dict:
        body = self._rewrite_model(body)
        body = self._apply_contract_fixed_params(body)
        body.pop("stream", None)
        body["stream"] = False

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/chat/completions",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        )
        if resp.is_error:
            # Preserve the upstream diagnostic in server logs.  The public
            # error is intentionally normalized, but an empty/hidden error
            # made GLM 400s impossible to distinguish from an empty response.
            logging.getLogger(__name__).warning(
                "OpenAI-compatible upstream chat/completions failed: status=%s body=%s",
                resp.status_code,
                resp.text[:2000],
            )
        resp.raise_for_status()
        return resp.json()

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
        body = self._rewrite_model(body)
        body = self._apply_contract_fixed_params(body)
        body["stream"] = True
        # 请求上游在流式最后一个 chunk 返回准确的 token 用量
        body.setdefault("stream_options", {})["include_usage"] = True

        client = await self._get_client()
        async with client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        ) as resp:
            if resp.status_code >= 400:
                await resp.aread()
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        yield "data: [DONE]\n\n"
                        break
                    # 回写模型名为对外名称
                    try:
                        chunk = json.loads(data)
                        chunk["model"] = self.channel_model.model_name
                        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    except json.JSONDecodeError:
                        yield f"data: {data}\n\n"

    async def embeddings(self, body: dict) -> dict:
        body = self._rewrite_model(body)

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/embeddings",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def image_generations(self, body: dict) -> dict:
        if self._uses_responses_image_api():
            return await self._responses_image_generations(body)

        body = self._rewrite_model(body)
        body.pop("watermark", None)

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/images/generations",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def _uses_responses_image_api(self) -> bool:
        endpoint_type = getattr(self.channel_model, "endpoint_type", None)
        if not endpoint_type:
            endpoint_type = getattr(self.channel_model, "endpoint_type_resolved", None)
        if endpoint_type:
            return endpoint_type == "responses"
        model = (getattr(self.channel_model, "upstream_model", "") or "").lower()
        if is_dmx_seedream_image_model(model):
            return True
        return "wan" in model and any(key in model for key in ("t2i", "i2i", "image"))

    def _build_responses_image_body(self, body: dict) -> dict:
        prompt = str(body.get("prompt", "") or "")
        if is_dmx_seedream_image_model(getattr(self.channel_model, "upstream_model", "")):
            output_format = str(body.get("output_format") or body.get("response_format") or "png").lower()
            if output_format not in {"png", "jpeg"}:
                output_format = "png"
            response_format = str(body.get("response_format") or "url").lower()
            if response_format not in {"url", "b64_json"}:
                response_format = "url"
            return {
                "model": self.channel_model.upstream_model,
                "input": prompt,
                "size": _seedream_image_size(body.get("size")),
                "stream": False,
                "output_format": output_format,
                "response_format": response_format,
                "watermark": _coerce_bool(body.get("watermark"), True),
            }

        size = str(body.get("size", "") or "1280*1280")
        if "x" in size.lower():
            size = size.lower().replace("x", "*")
        watermark = _coerce_bool(body.get("watermark"), True)

        return {
            "model": self.channel_model.upstream_model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [{"text": prompt}],
                    }
                ]
            },
            "parameters": {
                "n": 1,
                "size": size,
                "watermark": watermark,
                "prompt_extend": True,
            },
        }

    async def _responses_image_generations(self, body: dict) -> dict:
        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/responses",
            headers=self._get_headers(),
            json=self._build_responses_image_body(body),
            timeout=self.timeout,
        )
        resp.raise_for_status()
        raw = resp.json()

        data = []
        for output in raw.get("output", []) or []:
            for content in output.get("content", []) or []:
                if content.get("type") == "image" and content.get("text"):
                    data.append({"url": content["text"]})
                elif content.get("type") == "output_text" and content.get("text"):
                    for url in _extract_markdown_image_urls(content["text"]):
                        data.append({"url": url})

        return {
            "created": int(time.time()),
            "data": data,
            "usage": raw.get("usage") or {},
            "request_id": raw.get("request_id"),
            "raw_response": raw,
        }

    async def audio_transcription(self, form_data: dict, file_content: bytes, file_name: str) -> dict:
        form_data = form_data.copy()
        form_data["model"] = self.channel_model.upstream_model

        headers = self._get_auth_headers()
        # multipart/form-data — 不设置 Content-Type，让 httpx 自动处理
        files = {"file": (file_name, file_content)}
        data = {k: str(v) for k, v in form_data.items()}

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/audio/transcriptions",
            headers=headers,
            data=data,
            files=files,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def audio_speech(self, body: dict) -> tuple:
        body = self._rewrite_model(body)

        # 确定响应的 content-type
        response_format = body.get("response_format", "mp3")
        content_type_map = {
            "mp3": "audio/mpeg",
            "opus": "audio/opus",
            "aac": "audio/aac",
            "flac": "audio/flac",
            "wav": "audio/wav",
            "pcm": "audio/pcm",
        }
        content_type = content_type_map.get(response_format, "audio/mpeg")

        # audio_speech 需要独立客户端管理流式响应生命周期
        client = httpx.AsyncClient(timeout=self.timeout)

        resp = await client.send(
            client.build_request(
                "POST",
                f"{self.base_url}/audio/speech",
                headers=self._get_headers(),
                json=body,
            ),
            stream=True,
        )
        if resp.status_code >= 400:
            await resp.aread()
        resp.raise_for_status()

        async def audio_stream():
            try:
                async for chunk in resp.aiter_bytes(chunk_size=4096):
                    yield chunk
            finally:
                await resp.aclose()
                await client.aclose()

        return audio_stream(), content_type

    async def completions(self, body: dict) -> dict:
        body = self._rewrite_model(body)
        body.pop("stream", None)
        body["stream"] = False

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/completions",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def completions_stream(self, body: dict):
        body = self._rewrite_model(body)
        body["stream"] = True

        client = await self._get_client()
        async with client.stream(
            "POST",
            f"{self.base_url}/completions",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        ) as resp:
            if resp.status_code >= 400:
                await resp.aread()
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        yield "data: [DONE]\n\n"
                        break
                    try:
                        chunk = json.loads(data)
                        chunk["model"] = self.channel_model.model_name
                        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    except json.JSONDecodeError:
                        yield f"data: {data}\n\n"

    async def moderations(self, body: dict) -> dict:
        body = self._rewrite_model(body)

        client = await self._get_client()
        resp = await client.post(
            f"{self.base_url}/moderations",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()
