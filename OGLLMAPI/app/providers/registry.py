from app.models.channel import Channel, ChannelModel
from app.providers.base import ProviderAdapter
from app.providers.openai_provider import OpenAIProvider
from app.providers.anthropic_provider import AnthropicProvider
from app.providers.google_provider import GoogleGeminiProvider
from app.providers.vidu_provider import ViduProvider
from app.providers.kling_provider import KlingProvider

# 供应商 -> 适配器映射
PROVIDER_MAP: dict[str, type[ProviderAdapter]] = {
    "openai": OpenAIProvider,
    "deepseek": OpenAIProvider,
    "zhipu": OpenAIProvider,
    "qwen": OpenAIProvider,
    "moonshot": OpenAIProvider,
    "baichuan": OpenAIProvider,
    "minimax": OpenAIProvider,
    "yi": OpenAIProvider,
    "ollama": OpenAIProvider,
    "vllm": OpenAIProvider,
    "siliconflow": OpenAIProvider,     # SiliconFlow OpenAI 兼容
    "custom": OpenAIProvider,          # 任何 OpenAI 兼容的自定义服务
    "azure": OpenAIProvider,            # Azure OpenAI 也用 OpenAI 格式
    "anthropic": AnthropicProvider,
    "google": OpenAIProvider,           # Google Gemini 的 OpenAI 兼容端点
    "gemini": GoogleGeminiProvider,     # Google Gemini 原生 API
    "vidu": ViduProvider,
    "kling": KlingProvider,
}


def get_provider(channel: Channel, channel_model: ChannelModel) -> ProviderAdapter:
    """根据渠道供应商类型获取对应的适配器实例"""
    provider_cls = PROVIDER_MAP.get(channel.provider, OpenAIProvider)
    return provider_cls(channel, channel_model)
