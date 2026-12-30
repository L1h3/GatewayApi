from abc import ABC, abstractmethod
from typing import AsyncIterator

import copy
import httpx

from app.core.http_pool import get_client
from app.core.upstream_headers import bearer_auth_headers
from app.models.channel import Channel


class ProviderAdapter(ABC):
    """上游供应商适配器基类"""

    def __init__(self, channel: Channel, channel_model):
        self.channel = channel
        self.channel_model = channel_model
        self.base_url = channel.base_url.rstrip("/")
        self.api_key = channel.api_key
        # Use per-channel timeout_seconds config, fallback to 120s
        timeout_val = float(getattr(channel, 'timeout_seconds', 0) or 30)
        if timeout_val <= 0:
            timeout_val = 120.0
        self.timeout = httpx.Timeout(timeout_val, connect=10.0)

    async def _get_client(self) -> httpx.AsyncClient:
        """获取共享连接池客户端（复用 TCP/TLS 连接）"""
        return await get_client(self.base_url, self.timeout)

    def _get_headers(self) -> dict:
        return bearer_auth_headers(self.api_key)

    def _get_auth_headers(self) -> dict:
        return bearer_auth_headers(self.api_key, content_type=None)

    def _rewrite_model(self, body: dict) -> dict:
        """将请求中的模型名替换为上游实际模型名"""
        body = body.copy()
        body["model"] = self.channel_model.upstream_model
        return body

    def _apply_contract_fixed_params(self, body: dict) -> dict:
        """按发布模型对外契约的固定参数覆写请求，用户传入的同名值不生效也不报错。

        契约由发布模型统一定义（contract_fixed_parameters），路由层已保证只有
        满足契约的渠道会被选中，因此各适配器在发给上游前直接套用即可。
        """
        pm = getattr(self.channel_model, "published_model", None)
        fixed = getattr(pm, "contract_fixed_parameters", None) if pm is not None else None
        # Legacy/partially loaded published-model bindings may not have the
        # contract snapshot relationship available. The channel SKU still
        # carries the upstream fixed parameters and must be authoritative;
        # otherwise a model such as kimi-k3 receives the UI's temperature
        # value instead of its required temperature=1.
        if not isinstance(fixed, dict) or not fixed:
            fixed = getattr(self.channel_model, "fixed_parameters", None)
        if not isinstance(fixed, dict) or not fixed:
            return body
        normalized = body.copy()
        for name, fixed_value in fixed.items():
            normalized[name] = fixed_value
        return normalized

    @abstractmethod
    async def chat_completions(self, body: dict) -> dict:
        """非流式 chat completion"""
        ...

    @abstractmethod
    async def chat_completions_stream(self, body: dict) -> AsyncIterator[str]:
        """流式 chat completion, yield SSE data lines"""
        ...

    @abstractmethod
    async def embeddings(self, body: dict) -> dict:
        """embeddings 接口"""
        ...

    async def anthropic_messages_stream(self, body: dict) -> AsyncIterator[str]:
        """Anthropic 原生 /messages 流式透传。

        仅当渠道本身实现了 Anthropic 协议时可用（provider=anthropic，或
        在渠道 extra_config 中显式开启）。上游不支持时抛出 404/405/501，
        调用方据此回退到 OpenAI 转换链路。这里逐事件原样转发，不做任何
        语义改写，保证 thinking/tool_use/cache 等字段不丢失。
        """
        body = copy.deepcopy(body)
        body["model"] = self.channel_model.upstream_model
        body["stream"] = True

        client = await self._get_client()
        async with client.stream(
            "POST",
            f"{self.base_url}/messages",
            headers=self._get_headers(),
            json=body,
            timeout=self.timeout,
        ) as resp:
            if resp.status_code >= 400:
                await resp.aread()
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    yield f"data: {line[6:]}\n\n"

    async def image_generations(self, body: dict) -> dict:
        """图片生成接口"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持图片生成")

    async def submit_media_task(self, body: dict) -> dict:
        """提交供应商原生异步媒体任务。"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持异步媒体任务")

    async def query_media_task(self, upstream_task_id: str) -> dict:
        """查询供应商原生异步媒体任务。"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持异步媒体任务查询")

    async def audio_transcription(self, form_data: dict, file_content: bytes, file_name: str) -> dict:
        """音频转写接口"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持音频转写")

    async def audio_speech(self, body: dict) -> tuple[AsyncIterator[bytes], str]:
        """文字转语音接口，返回 (audio_iterator, content_type)"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持语音合成")

    async def completions(self, body: dict) -> dict:
        """非流式 legacy completions"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持 completions")

    async def completions_stream(self, body: dict) -> AsyncIterator[str]:
        """流式 legacy completions, yield SSE data lines"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持流式 completions")

    async def moderations(self, body: dict) -> dict:
        """内容审核接口"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持内容审核")
