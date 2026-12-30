"""可灵原厂图片异步任务适配器。

平台客户端始终调用统一的 ``/v1/responses`` 异步任务接口；本模块负责把该请求
转换为可灵 Image 3.0 原厂的创建任务和单任务查询流程。
"""

from __future__ import annotations

import asyncio
import time

from typing import AsyncIterator

from app.providers.base import ProviderAdapter


_SUPPORTED_PROFILES = frozenset({"kling_text2image"})
_RUNNING_STATES = frozenset({"submitted", "processing", "pending", "queued", "running"})
_SUCCESS_STATES = frozenset({"succeed", "succeeded", "success", "completed", "done"})
_FAILED_STATES = frozenset({"failed", "failure", "error", "cancelled", "canceled"})


class KlingProvider(ProviderAdapter):
    """仅实现已确认的 Kling Image 3.0 原厂文生图能力。"""

    _poll_interval_seconds = 2.0
    _max_poll_seconds = 120.0

    def __init__(self, channel, channel_model):
        super().__init__(channel, channel_model)
        self._sleep = asyncio.sleep

    async def chat_completions(self, body: dict) -> dict:
        raise NotImplementedError("可灵原厂图片渠道不支持对话模型")

    async def chat_completions_stream(self, body: dict) -> AsyncIterator[str]:
        raise NotImplementedError("可灵原厂图片渠道不支持对话流式输出")
        yield ""  # pragma: no cover - 保持 async generator 类型

    async def embeddings(self, body: dict) -> dict:
        raise NotImplementedError("可灵原厂图片渠道不支持向量模型")

    def _protocol_profile(self) -> str:
        return str(
            getattr(self.channel_model, "protocol_profile_resolved", None)
            or getattr(self.channel_model, "protocol_profile", None)
            or ""
        ).strip()

    @staticmethod
    def _extract_prompt(body: dict) -> str:
        prompt = body.get("prompt")
        if isinstance(prompt, str) and prompt.strip():
            return prompt.strip()

        raw_input = body.get("input")
        if isinstance(raw_input, str):
            return raw_input.strip()
        if isinstance(raw_input, dict):
            for key in ("prompt", "text", "content"):
                value = raw_input.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        if isinstance(raw_input, list):
            parts: list[str] = []
            for item in raw_input:
                if not isinstance(item, dict):
                    continue
                value = item.get("text") or item.get("content")
                if isinstance(value, str) and value.strip():
                    parts.append(value.strip())
            if parts:
                return "\n".join(parts)
        return ""

    @staticmethod
    def _aspect_ratio(size: object) -> str:
        raw_size = str(size or "").strip().lower().replace("*", "x")
        if "x" in raw_size:
            try:
                width, height = (int(part.strip()) for part in raw_size.split("x", 1))
                if width > 0 and height > 0:
                    from math import gcd

                    divisor = gcd(width, height)
                    return f"{width // divisor}:{height // divisor}"
            except (TypeError, ValueError):
                pass
        return "1:1"

    def _build_image_payload(self, body: dict) -> dict:
        if self._protocol_profile() not in _SUPPORTED_PROFILES:
            profile = self._protocol_profile() or "未配置"
            raise ValueError(f"不支持的可灵图片调用档案：{profile}")

        prompt = self._extract_prompt(body)
        if not prompt:
            raise ValueError("可灵文生图缺少 prompt")

        params = body.get("parameters") if isinstance(body.get("parameters"), dict) else {}
        resolution = str(params.get("resolution") or body.get("resolution") or "2k").strip().lower()
        if resolution not in {"1k", "2k"}:
            resolution = "2k"

        payload = {
            "model_name": self.channel_model.upstream_model,
            "prompt": prompt,
            "n": 1,
            "resolution": resolution,
            "aspect_ratio": self._aspect_ratio(params.get("size") or body.get("size")),
            "watermark_info": {"enabled": bool(params.get("watermark", body.get("watermark", True)))},
        }
        negative_prompt = str(params.get("negative_prompt") or body.get("negative_prompt") or "").strip()
        if negative_prompt:
            payload["negative_prompt"] = negative_prompt
        return payload

    @staticmethod
    def _error_message(raw: dict, fallback: str) -> str:
        return str(
            raw.get("message")
            or raw.get("error")
            or raw.get("detail")
            or fallback
        ).strip()

    @staticmethod
    def _task_state(raw: dict) -> str:
        data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
        return str(data.get("task_status") or raw.get("task_status") or raw.get("status") or "").lower()

    @staticmethod
    def _task_images(raw: dict) -> list[dict]:
        data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
        task_result = data.get("task_result") if isinstance(data.get("task_result"), dict) else {}
        images = task_result.get("images") if isinstance(task_result.get("images"), list) else []
        result: list[dict] = []
        for image in images:
            if not isinstance(image, dict):
                continue
            url = str(image.get("url") or "").strip()
            if url:
                result.append({"url": url})
        return result

    async def submit_media_task(self, body: dict) -> dict:
        client = await self._get_client()
        create_response = await client.post(
            f"{self.base_url}/v1/images/generations",
            headers=self._get_headers(),
            json=self._build_image_payload(body),
            timeout=self.timeout,
        )
        create_response.raise_for_status()
        created = create_response.json()
        if not isinstance(created, dict) or int(created.get("code", 0) or 0) != 0:
            raise ValueError(self._error_message(created if isinstance(created, dict) else {}, "可灵创建图片任务失败"))

        create_data = created.get("data") if isinstance(created.get("data"), dict) else {}
        task_id = str(create_data.get("task_id") or "").strip()
        if not task_id:
            raise ValueError("可灵创建图片任务成功但未返回任务 ID")
        return {
            "upstream_task_id": task_id,
            "raw_response": created,
        }

    async def query_media_task(self, upstream_task_id: str) -> dict:
        task_id = str(upstream_task_id or "").strip()
        if not task_id:
            raise ValueError("可灵图片任务查询缺少任务 ID")

        client = await self._get_client()
        query_response = await client.get(
            f"{self.base_url}/v1/images/generations/{task_id}",
            headers=self._get_auth_headers(),
            timeout=self.timeout,
        )
        query_response.raise_for_status()
        current = query_response.json()
        if not isinstance(current, dict) or int(current.get("code", 0) or 0) != 0:
            raise ValueError(self._error_message(current if isinstance(current, dict) else {}, "可灵查询图片任务失败"))

        state = self._task_state(current)
        if state in _SUCCESS_STATES:
            images = self._task_images(current)
            if not images:
                return {
                    "status": "failed",
                    "result_url": None,
                    "result_data": current,
                    "error_message": "可灵图片任务已完成但未返回图片 URL",
                }
            return {
                "status": "success",
                "result_url": images[0]["url"],
                "result_data": current,
                "error_message": None,
            }
        if state in _FAILED_STATES:
            return {
                "status": "failed",
                "result_url": None,
                "result_data": current,
                "error_message": self._error_message(current, "可灵图片任务失败"),
            }
        if state not in _RUNNING_STATES:
            return {
                "status": "failed",
                "result_url": None,
                "result_data": current,
                "error_message": f"可灵图片任务返回未知状态：{state or '空'}",
            }
        return {
            "status": "running",
            "result_url": None,
            "result_data": current,
            "error_message": None,
        }

    async def image_generations(self, body: dict) -> dict:
        submitted = await self.submit_media_task(body)
        task_id = submitted["upstream_task_id"]
        started_at = time.monotonic()
        while time.monotonic() - started_at <= self._max_poll_seconds:
            current = await self.query_media_task(task_id)
            if current["status"] == "success":
                return {
                    "created": int(time.time()),
                    "data": [{"url": current["result_url"]}],
                    "usage": {},
                    "upstream_task_id": task_id,
                    "raw_response": current.get("result_data"),
                }
            if current["status"] == "failed":
                raise ValueError(current.get("error_message") or "可灵图片任务失败")
            await self._sleep(self._poll_interval_seconds)

        raise TimeoutError("可灵图片生成超时，请稍后重试")
