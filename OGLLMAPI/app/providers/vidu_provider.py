"""Vidu 原厂异步媒体任务适配器。

调用方只使用平台接口；本模块负责将平台统一媒体请求转换为 Vidu 原厂的
Token 鉴权、提交路径和任务查询格式。
"""

from __future__ import annotations

from typing import AsyncIterator

from app.providers.base import ProviderAdapter


_PROFILE_PATHS = {
    "vidu_text2video": "/ent/v2/text2video",
    # Vidu 当前原厂文档将图生视频接口命名为 reference2video。
    "vidu_img2video": "/ent/v2/reference2video",
    "vidu_text2image": "/ent/v2/reference2image",
}

_RUNNING_STATES = {"created", "queueing", "queued", "processing", "running", "pending"}
_SUCCESS_STATES = {"success", "succeeded", "completed", "done"}
_FAILED_STATES = {"failed", "failure", "cancelled", "canceled", "error"}

_ACTIONABLE_ERROR_MESSAGES = {
    "creditinsufficient": "Vidu 渠道账户积分不足，请充值或切换其他可用渠道",
    "insufficientcredit": "Vidu 渠道账户积分不足，请充值或切换其他可用渠道",
}


class ViduProvider(ProviderAdapter):
    """仅实现 Vidu 已确认的原生异步媒体能力。"""

    def _get_headers(self) -> dict:
        return {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "application/json",
        }

    async def chat_completions(self, body: dict) -> dict:
        raise NotImplementedError("Vidu 原生渠道不支持对话模型")

    async def chat_completions_stream(self, body: dict) -> AsyncIterator[str]:
        raise NotImplementedError("Vidu 原生渠道不支持对话流式输出")
        yield ""  # pragma: no cover - 保持 async generator 类型

    async def embeddings(self, body: dict) -> dict:
        raise NotImplementedError("Vidu 原生渠道不支持向量模型")

    def _protocol_profile(self) -> str:
        return str(
            getattr(self.channel_model, "protocol_profile_resolved", None)
            or getattr(self.channel_model, "protocol_profile", None)
            or ""
        ).strip()

    @staticmethod
    def _extract_prompt(raw_input) -> str:
        if isinstance(raw_input, str):
            return raw_input.strip()
        if isinstance(raw_input, dict):
            return str(
                raw_input.get("prompt")
                or raw_input.get("text")
                or raw_input.get("content")
                or ""
            ).strip()
        if isinstance(raw_input, list):
            for item in raw_input:
                if isinstance(item, str) and item.strip():
                    return item.strip()
                if isinstance(item, dict):
                    text = item.get("prompt") or item.get("text") or item.get("content")
                    if text:
                        return str(text).strip()
        return ""

    @staticmethod
    def _extract_images(body: dict) -> list[str]:
        values: list[object] = []
        raw_input = body.get("input")
        if isinstance(raw_input, dict):
            values.extend(raw_input.get("reference_images") or raw_input.get("images") or [])
        elif isinstance(raw_input, list):
            for item in raw_input:
                if isinstance(item, dict):
                    value = item.get("image_url") or item.get("url") or item.get("image")
                    if value:
                        values.append(value)
        for source in (body, body.get("parameters") or {}):
            if isinstance(source, dict):
                values.extend(source.get("reference_images") or source.get("images") or [])

        images: list[str] = []
        for value in values:
            if isinstance(value, dict):
                value = value.get("url")
            text = str(value or "").strip()
            if text and text not in images:
                images.append(text)
        return images

    @staticmethod
    def _aspect_ratio(params: dict) -> str:
        explicit = str(params.get("aspect_ratio") or params.get("ratio") or "").strip()
        if explicit:
            return explicit
        raw_size = str(params.get("size") or "").lower().replace("*", "x")
        if "x" in raw_size:
            try:
                width, height = (int(part.strip()) for part in raw_size.split("x", 1))
                if width > 0 and height > 0:
                    from math import gcd

                    divisor = gcd(width, height)
                    return f"{width // divisor}:{height // divisor}"
            except (TypeError, ValueError):
                pass
        return "16:9"

    @staticmethod
    def _resolution(params: dict, *, image: bool = False) -> str:
        configured = str(params.get("resolution") or "").strip()
        if configured:
            return configured
        raw_size = str(params.get("size") or "").lower().replace("*", "x")
        if raw_size:
            try:
                _, height = (int(part.strip()) for part in raw_size.split("x", 1))
                if height in {540, 720, 1080}:
                    return f"{height}p"
            except (TypeError, ValueError):
                pass
        return "1080p" if image else "720p"

    def _build_media_payload(self, body: dict) -> dict:
        profile = self._protocol_profile()
        if profile not in _PROFILE_PATHS:
            raise ValueError(f"不支持的 Vidu 调用档案：{profile or '未配置'}")

        params = body.get("parameters") if isinstance(body.get("parameters"), dict) else {}
        prompt = self._extract_prompt(body.get("input"))
        payload = {
            "model": self.channel_model.upstream_model,
            "prompt": prompt,
            "aspect_ratio": self._aspect_ratio(params),
            "resolution": self._resolution(params, image=profile == "vidu_text2image"),
        }

        if profile in {"vidu_text2video", "vidu_img2video"}:
            duration = params.get("duration", body.get("duration", 5))
            try:
                payload["duration"] = int(float(duration))
            except (TypeError, ValueError) as exc:
                raise ValueError("Vidu 视频任务的 duration 必须是整数秒") from exc

        if profile in {"vidu_img2video", "vidu_text2image"}:
            images = self._extract_images(body)
            if profile == "vidu_img2video" and not images:
                raise ValueError("Vidu 图生视频需要至少提供一张公网可访问的参考图片")
            if images:
                payload["images"] = images

        # 调用档案不维护完整的上游字段白名单。已经消费的规格字段由 SKU
        # 负责锁定/校验，其余 parameters 原样交给上游决定是否支持。这样新增的
        # 非计价能力无需先修改网关；一旦某字段影响价格，再把它提升为 SKU 规格。
        consumed = {
            "model", "prompt", "text", "content", "resolution", "duration",
            "aspect_ratio", "ratio", "size", "reference_images", "images",
        }
        for key, value in params.items():
            if key in consumed or value in (None, ""):
                continue
            payload[key] = value
        return payload

    @staticmethod
    def _task_error_message(raw_response: dict) -> str:
        """将 Vidu 任务终态转换为可直接处理的中文错误提示。"""
        code = str(raw_response.get("err_code") or raw_response.get("code") or "").strip().lower()
        if code in _ACTIONABLE_ERROR_MESSAGES:
            return _ACTIONABLE_ERROR_MESSAGES[code]
        return str(
            raw_response.get("err_msg")
            or raw_response.get("message")
            or raw_response.get("error")
            or raw_response.get("detail")
            or "Vidu 任务失败"
        )

    async def submit_media_task(self, body: dict) -> dict:
        profile = self._protocol_profile()
        path = _PROFILE_PATHS.get(profile)
        if not path:
            raise ValueError(f"不支持的 Vidu 调用档案：{profile or '未配置'}")

        client = await self._get_client()
        response = await client.post(
            f"{self.base_url}{path}",
            headers=self._get_headers(),
            json=self._build_media_payload(body),
            timeout=self.timeout,
        )
        response.raise_for_status()
        raw_response = response.json()
        upstream_task_id = raw_response.get("task_id") or raw_response.get("id")
        if not upstream_task_id:
            raise ValueError("Vidu 提交成功但响应中未返回任务 ID")
        return {
            "upstream_task_id": str(upstream_task_id),
            "raw_response": raw_response,
        }

    async def query_media_task(self, upstream_task_id: str) -> dict:
        client = await self._get_client()
        response = await client.get(
            f"{self.base_url}/ent/v2/tasks/{upstream_task_id}/creations",
            headers=self._get_headers(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        raw_response = response.json()
        upstream_state = str(raw_response.get("state") or raw_response.get("status") or "").lower()
        if upstream_state in _SUCCESS_STATES:
            creations = raw_response.get("creations") or []
            first = creations[0] if creations and isinstance(creations[0], dict) else {}
            result_url = first.get("url") or first.get("watermarked_url") or first.get("cover_url")
            if not result_url:
                return {
                    "status": "running",
                    "result_url": None,
                    "result_data": raw_response,
                    "error_message": None,
                }
            return {
                "status": "success",
                "result_url": str(result_url),
                "result_data": raw_response,
                "error_message": None,
            }
        if upstream_state in _FAILED_STATES:
            return {
                "status": "failed",
                "result_url": None,
                "result_data": raw_response,
                "error_message": self._task_error_message(raw_response),
            }
        return {
            "status": "running",
            "result_url": None,
            "result_data": raw_response,
            "error_message": None,
        }
