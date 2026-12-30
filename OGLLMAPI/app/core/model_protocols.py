"""模型协议推断与默认配置。"""

from __future__ import annotations

from fastapi import HTTPException


ENDPOINT_OPTIONS = {
    "chat_completions",
    "embeddings",
    "images_generations",
    "responses",
    "audio_speech",
    "audio_transcriptions",
    "rerank",
}

# ``endpoint_type`` 是用户调用的平台能力入口；``protocol_profile`` 是平台
# 向上游转换请求和解析结果时使用的内部规则。二者不能任意组合。
#
# 此映射是服务端的最终防线：页面会根据它自动展示用户接口，但直接调用管理
# API 时也不能把“Vidu 文生视频”这类规则误配到对话入口。
PROFILE_ENDPOINT_TYPES = {
    "openai_chat": "chat_completions",
    "openai_embedding": "embeddings",
    "openai_image": "images_generations",
    "openai_tts": "audio_speech",
    "openai_transcription": "audio_transcriptions",
    "rerank_default": "rerank",
    "responses_default": "responses",
    "responses_media": "responses",
    "dmx_responses_image": "responses",
    "dmx_vidu_text2video": "responses",
    "vidu_text2video": "responses",
    "vidu_img2video": "responses",
    "vidu_text2image": "responses",
    "kling_text2image": "responses",
}

VIDU_MEDIA_PROFILES = frozenset({
    "vidu_text2video",
    "vidu_img2video",
    "vidu_text2image",
})

KLING_IMAGE_PROFILES = frozenset({
    "kling_text2image",
})

ASYNC_IMAGE_PROFILES = frozenset({
    "dmx_responses_image",
    "vidu_text2image",
    "kling_text2image",
})

ASYNC_MEDIA_PROFILES = VIDU_MEDIA_PROFILES | KLING_IMAGE_PROFILES | frozenset({
    "responses_media",
    "dmx_responses_image",
    "dmx_vidu_text2video",
})


def endpoint_type_for_protocol_profile(profile: str | None) -> str | None:
    """返回某上游适配方式可承接的唯一平台能力入口。"""
    return PROFILE_ENDPOINT_TYPES.get(str(profile or "").strip())


def validate_protocol_profile_endpoint(
    endpoint_type: str | None,
    protocol_profile: str | None,
) -> None:
    """拒绝平台能力入口与上游适配方式不匹配的 SKU 配置。"""
    expected = endpoint_type_for_protocol_profile(protocol_profile)
    actual = normalize_endpoint_type(endpoint_type)
    if expected and expected != actual:
        raise HTTPException(
            status_code=422,
            detail=(
                f"上游适配方式 {protocol_profile} 只能用于平台能力入口 {expected}，"
                f"当前选择为 {actual}"
            ),
        )


def is_vidu_media_profile(profile: str | None) -> bool:
    """判断模型绑定是否为已支持的 Vidu 原生异步媒体档案。"""
    return str(profile or "").strip() in VIDU_MEDIA_PROFILES


def is_kling_image_profile(profile: str | None) -> bool:
    """判断模型绑定是否为已支持的 Kling 原厂图片档案。"""
    return str(profile or "").strip() in KLING_IMAGE_PROFILES


def is_async_image_profile(profile: str | None) -> bool:
    """判断公开契约是否应通过异步任务入口提交图片生成。"""
    return str(profile or "").strip() in ASYNC_IMAGE_PROFILES


def is_async_media_profile(profile: str | None) -> bool:
    """判断公开契约是否应通过平台媒体任务生命周期处理。"""
    return str(profile or "").strip() in ASYNC_MEDIA_PROFILES


def is_dmx_seedream_image_model(model_name: str) -> bool:
    return "seedream" in (model_name or "").lower()


def infer_endpoint_type(model_name: str, category: str | None = None) -> str:
    n = (model_name or "").lower()
    cat = (category or "").lower()

    if cat == "embedding" or any(k in n for k in ("embedding", "embed", "bge-", "gte-")):
        return "embeddings"
    if cat == "rerank" or any(k in n for k in ("reranker", "rerank")):
        return "rerank"
    if cat == "tts" or any(k in n for k in ("tts", "speech")):
        return "audio_speech"
    if cat == "transcribe" or any(k in n for k in ("transcribe", "whisper", "stt")):
        return "audio_transcriptions"
    if cat == "video":
        return "responses"
    if cat == "image":
        if is_dmx_seedream_image_model(n):
            return "responses"
        if "wan" in n and any(k in n for k in ("t2i", "i2i", "image")):
            return "responses"
        if "kling" in n or "vidu" in n:
            return "responses"
        return "images_generations"
    if any(k in n for k in ("gpt-image", "dall-e", "imagen")):
        return "images_generations"

    return "chat_completions"


def infer_protocol_profile(model_name: str, category: str | None = None, endpoint_type: str | None = None) -> str:
    n = (model_name or "").lower()
    endpoint = endpoint_type or infer_endpoint_type(model_name, category)

    if endpoint == "responses":
        if is_dmx_seedream_image_model(n):
            return "dmx_responses_image"
        if "wan" in n and any(k in n for k in ("t2i", "i2i", "image")):
            return "dmx_responses_image"
        if (category or "").lower() == "image" and "kling" in n:
            return "kling_text2image"
        if (category or "").lower() == "image" and "vidu" in n:
            return "vidu_text2image"
        if "wan" in n or "seedance" in n or "sora" in n or "kling" in n or (category or "").lower() == "video":
            return "responses_media"
        return "responses_default"
    if endpoint == "images_generations":
        if "kling" in n:
            return "kling_text2image"
        return "openai_image"
    if endpoint == "embeddings":
        return "openai_embedding"
    if endpoint == "audio_speech":
        return "openai_tts"
    if endpoint == "audio_transcriptions":
        return "openai_transcription"
    if endpoint == "rerank":
        return "rerank_default"
    return "openai_chat"


def normalize_endpoint_type(value: str | None, model_name: str = "", category: str | None = None) -> str:
    raw = (value or "").strip()
    return raw if raw in ENDPOINT_OPTIONS else infer_endpoint_type(model_name, category)
