"""对外模型管理 — 统一管理模型发布、定价、渠道绑定"""

import csv
import asyncio
import io
import mimetypes
import os
import re
import uuid
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.auth import require_super_admin, get_current_user
from app.models.user import User
from app.models.channel import Channel, ChannelModel
from app.models.published_model import PublishedModel, ModelProvider
from app.core.cache import invalidate_channel_cache
from app.core.model_protocols import (
    endpoint_type_for_protocol_profile,
    infer_endpoint_type,
    infer_protocol_profile,
    is_dmx_seedream_image_model,
    is_kling_image_profile,
    is_vidu_media_profile,
    normalize_endpoint_type,
)
from app.core.public_model_contract import contract_profile_for_model, provider_matches_public_contract
from app.core.model_provider_utils import (
    loaded_channel,
    loaded_channel_models,
    provider_has_usable_channel,
)
from app.core.json_safety import finite_float, json_safe_value
from app.core.channel_sku_profiles import (
    public_contract_label,
    public_contract_profile_for_upstream_profile,
    upstream_adapter_label,
)
from app.core.channel_balance_sync import query_upstream_balance
from app.core.upstream_headers import api_key_headers, bearer_auth_headers
from app.config import now_shanghai

router = APIRouter(prefix="/published-models", tags=["模型管理"])
EXAMPLE_ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), "storage", "example-assets")

EXPORT_COLUMNS = [
    ("model_id", "模型ID"),
    ("display_name", "显示名称"),
    ("category", "分类"),
    ("pricing_mode", "计费模式"),
    ("is_published", "已发布"),
    ("is_hot", "火热标签"),
    ("provider_count", "可用渠道数"),
    ("provider_channel_names", "支撑渠道"),
    ("test_status", "检测状态"),
    ("test_latency_ms", "检测延迟ms"),
    ("tested_at", "检测时间"),
    ("cost_input", "渠道价-输入"),
    ("cost_output", "渠道价-输出"),
    ("cost_cache_creation", "渠道价-缓存写入"),
    ("cost_cache_read", "渠道价-缓存读取"),
    ("cost_per_request", "渠道价-按次"),
    ("cost_per_second", "渠道价-按秒"),
    ("cap_input", "市场价-输入"),
    ("cap_output", "市场价-输出"),
    ("cap_cache_creation", "市场价-缓存写入"),
    ("cap_cache_read", "市场价-缓存读取"),
    ("cap_per_request", "市场价-按次"),
    ("cap_per_second", "市场价-按秒"),
    ("sale_input", "平台价-输入"),
    ("sale_output", "平台价-输出"),
    ("sale_cache_creation", "平台价-缓存写入"),
    ("sale_cache_read", "平台价-缓存读取"),
    ("sale_per_request", "平台价-按次"),
    ("sale_per_second", "平台价-按秒"),
    ("limited_sale_status", "限时售价状态"),
    ("limited_sale_starts_at", "限时售价开始"),
    ("limited_sale_ends_at", "限时售价结束"),
    ("effective_sale_input", "当前售价-输入"),
    ("effective_sale_output", "当前售价-输出"),
    ("effective_sale_per_request", "当前售价-按次"),
    ("effective_sale_per_second", "当前售价-按秒"),
    ("distribution_commission_cap_rate", "渠道分成比例"),
    ("markup_ratio", "加价倍率"),
    ("context_length", "上下文长度"),
    ("tags", "标签"),
    ("test_error", "检测错误"),
]


def _guess_category(name: str) -> str:
    """根据模型名推断分类"""
    n = name.lower()
    if any(k in n for k in ("embedding", "embed", "bge-", "gte-")):
        return "embedding"

    if is_dmx_seedream_image_model(n):
        return "image"

    # 先识别图片转视频/文生视频，避免 image2video 被 image 抢先命中
    if any(k in n for k in (
        "image2video", "text2video", "sora", "video", "kling", "vidu", "runway",
        "luma", "pika", "cogvideo", "hailuo", "seedance", "t2v", "i2v", "r2v",
    )):
        return "video"

    # 再识别文生图/图生图，避免像 wan2.6-image、wan2.6-t2i 这类模型被误判成视频
    if any(k in n for k in (
        "dall-e", "imagen", "image", "flux", "cogview", "stable-diffusion", "sd-",
        "t2i", "i2i", "text2image", "image2image",
    )):
        return "image"

    # wan 系列单独细分，避免一刀切
    if "wan" in n:
        if any(k in n for k in ("t2i", "i2i", "image")):
            return "image"
        if any(k in n for k in ("t2v", "i2v", "r2v", "video", "-get", "_get")):
            return "video"

    if any(k in n for k in ("tts", "speech")):
        return "tts"
    if any(k in n for k in ("transcribe", "whisper", "stt")):
        return "transcribe"
    if any(k in n for k in ("reranker", "rerank")):
        return "rerank"
    return "chat"


_SMART_DISCOVERY_PROFILE_CATEGORIES = {
    "openai_embedding": "embedding",
    "openai_image": "image",
    "openai_tts": "audio",
    "openai_transcription": "audio",
    "rerank_default": "rerank",
    "dmx_responses_image": "image",
    "dmx_vidu_text2video": "video",
    "vidu_text2video": "video",
    "vidu_img2video": "video",
    "vidu_text2image": "image",
    "kling_text2image": "image",
}

_SMART_DISCOVERY_ENDPOINT_CATEGORIES = {
    "embeddings": "embedding",
    "images_generations": "image",
    "audio_speech": "audio",
    "audio_transcriptions": "audio",
    "rerank": "rerank",
}


def _smart_discovery_category_signal(channel_model: ChannelModel, fallback_name: str | None = None) -> tuple[str, int]:
    """Infer catalog category, preferring explicit SKU contract over model-name guesses."""
    profile = str(getattr(channel_model, "protocol_profile", None) or "").strip()
    profile_category = _SMART_DISCOVERY_PROFILE_CATEGORIES.get(profile)
    if profile_category:
        return profile_category, 3

    endpoint = (
        endpoint_type_for_protocol_profile(profile)
        or str(getattr(channel_model, "endpoint_type", None) or "").strip()
    )
    endpoint_category = _SMART_DISCOVERY_ENDPOINT_CATEGORIES.get(endpoint)
    if endpoint_category:
        return endpoint_category, 2

    candidates = (
        fallback_name,
        getattr(channel_model, "public_model_key", None),
        getattr(channel_model, "model_name", None),
        getattr(channel_model, "upstream_model", None),
    )
    name = next((str(item).strip() for item in candidates if str(item or "").strip()), "")
    cat = _guess_category(name)
    if cat == "tts":
        return "audio", 1
    n = name.lower()
    if any(k in n for k in ("whisper", "cosyvoice", "sensevoice", "indextts")):
        return "audio", 1
    return cat, 1


def _smart_discovery_category_for_channel_model(channel_model: ChannelModel, fallback_name: str | None = None) -> str:
    return _smart_discovery_category_signal(channel_model, fallback_name)[0]


_PROBE_PROFILE_CATEGORIES = {
    "openai_chat": "chat",
    "openai_embedding": "embedding",
    "openai_image": "image",
    "openai_tts": "tts",
    "openai_transcription": "transcribe",
    "rerank_default": "rerank",
    "dmx_responses_image": "image",
    "dmx_vidu_text2video": "video",
    "vidu_text2video": "video",
    "vidu_img2video": "video",
    "vidu_text2image": "image",
    "kling_text2image": "image",
}

_PROBE_ENDPOINT_CATEGORIES = {
    "chat_completions": "chat",
    "embeddings": "embedding",
    "images_generations": "image",
    "audio_speech": "tts",
    "audio_transcriptions": "transcribe",
    "rerank": "rerank",
}


def _runtime_category_for_probe(
    model_name: str,
    endpoint_type: str | None = None,
    protocol_profile: str | None = None,
) -> str:
    """Infer the runnable probe category, preferring explicit SKU contract metadata."""
    profile = str(protocol_profile or "").strip()
    profile_category = _PROBE_PROFILE_CATEGORIES.get(profile)
    if profile_category:
        return profile_category

    endpoint = endpoint_type_for_protocol_profile(profile) or str(endpoint_type or "").strip()
    endpoint_category = _PROBE_ENDPOINT_CATEGORIES.get(endpoint)
    if endpoint_category:
        return endpoint_category

    return _guess_category(model_name or "")


def _infer_pricing_mode(category: str, data: dict) -> str:
    mode = (data.get("pricing_mode") or "").strip()
    if mode:
        return mode
    if data.get("sale_per_second") or data.get("cost_per_second") or data.get("cap_per_second"):
        return "second"
    if data.get("price_per_request") or data.get("sale_per_request") or data.get("cost_per_request"):
        return "request"
    if category == "video" and data.get("pricing_rules"):
        return "tiered_second"
    return "token"


def _default_markup_ratio(data: dict) -> float:
    try:
        raw = data.get("markup_ratio")
        return float(raw) if raw is not None else 1.3
    except (TypeError, ValueError):
        return 1.3


def _float_value(data: dict, key: str, default: float = 0.0) -> float:
    try:
        return float(data.get(key, default) or 0.0)
    except (TypeError, ValueError):
        return default


def _margin_rate(sale: float, cost: float) -> float | None:
    sale = float(sale or 0.0)
    cost = float(cost or 0.0)
    if sale <= 0:
        return None
    # 成本为 0 通常代表尚未配置成本价；为风控起见，不允许据此放大分成上限。
    if cost <= 0:
        return 0.0
    return max(0.0, min(1.0, (sale - cost) / sale))


def _pricing_margin_cap_rate(pricing: dict) -> float:
    mode = pricing.get("pricing_mode") or "token"
    if mode == "request":
        return _margin_rate(pricing.get("sale_per_request"), pricing.get("cost_per_request")) or 0.0
    if mode in {"second", "tiered_second"}:
        return _margin_rate(pricing.get("sale_per_second"), pricing.get("cost_per_second")) or 0.0

    rates = []
    for sale_key, cost_key in (
        ("sale_input", "cost_input"),
        ("sale_output", "cost_output"),
        ("sale_cache_creation", "cost_cache_creation"),
        ("sale_cache_read", "cost_cache_read"),
    ):
        rate = _margin_rate(pricing.get(sale_key), pricing.get(cost_key))
        if rate is not None:
            rates.append(rate)
    return min(rates) if rates else 0.0


def _distribution_commission_cap_rate(data: dict, pricing: dict) -> float | None:
    max_rate = _pricing_margin_cap_rate(pricing)
    has_input = "distribution_commission_cap_rate" in data
    if not has_input or data.get("distribution_commission_cap_rate") in (None, ""):
        return None
    requested = _float_value(data, "distribution_commission_cap_rate", 0.0)
    requested = max(0.0, min(1.0, requested))
    if requested > max_rate + 0.000001:
        raise HTTPException(
            status_code=400,
            detail=f"模型渠道分成上限不能高于当前模型毛利率 {max_rate * 100:.2f}%",
        )
    return round(requested, 6)


def _parse_datetime_field(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        raw = str(value).strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="限时售价时间格式不正确")
    if parsed.tzinfo is not None:
        return parsed.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
    return parsed


def _limited_sale_kwargs(data: dict, pricing_mode: str) -> dict:
    enabled = bool(data.get("limited_sale_enabled", False))
    starts_at = _parse_datetime_field(data.get("limited_sale_starts_at"))
    ends_at = _parse_datetime_field(data.get("limited_sale_ends_at"))

    result = {
        "limited_sale_enabled": enabled,
        "limited_sale_starts_at": starts_at,
        "limited_sale_ends_at": ends_at,
        "limited_sale_input": _float_value(data, "limited_sale_input"),
        "limited_sale_output": _float_value(data, "limited_sale_output"),
        "limited_sale_cache_creation": _float_value(data, "limited_sale_cache_creation"),
        "limited_sale_cache_read": _float_value(data, "limited_sale_cache_read"),
        "limited_sale_per_request": _float_value(data, "limited_sale_per_request"),
        "limited_sale_per_second": _float_value(data, "limited_sale_per_second"),
    }
    if not enabled:
        return result

    if not starts_at:
        starts_at = now_shanghai()
        result["limited_sale_starts_at"] = starts_at
    if not ends_at:
        raise HTTPException(status_code=400, detail="启用限时售价时必须填写结束时间")
    if ends_at <= starts_at:
        raise HTTPException(status_code=400, detail="限时售价结束时间必须晚于开始时间")

    negative_fields = [
        key for key in (
            "limited_sale_input", "limited_sale_output",
            "limited_sale_cache_creation", "limited_sale_cache_read",
            "limited_sale_per_request", "limited_sale_per_second",
        )
        if result[key] < 0
    ]
    if negative_fields:
        raise HTTPException(status_code=400, detail="限时售价不能为负数")

    return result


def _preferred_image_test_size(model_name: str) -> str:
    """为图片探活选择更保守的默认尺寸，避免新模型因过时尺寸直接 400。"""
    n = (model_name or "").lower()
    if "wan" in n and any(k in n for k in ("t2i", "i2i", "image")):
        return "1280*1280"
    if "gpt-image-1" in n:
        return "1024x1024"
    if "gemini" in n and "image" in n:
        return "1024x1024"
    return "1024x1024"


def _uses_minimal_image_test_payload(model_name: str) -> bool:
    return (model_name or "").lower().startswith("gpt-image-2")


def _channel_priority_value(channel: Channel | None) -> int:
    return int(getattr(channel, "priority", 0) or 0)


def _channel_weight_value(channel: Channel | None) -> int:
    return int(getattr(channel, "weight", 0) or 0)


def _binding_weight_value(mp: ModelProvider, channel: Channel | None) -> int:
    """绑定级分流权重；未配置时继承渠道权重，再缺省为 1。"""
    value = getattr(mp, "weight", None)
    if value is None or int(value or 0) <= 0:
        value = _channel_weight_value(channel)
    return max(1, int(value or 1))


def _normalize_binding_weight(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        weight = int(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="分流权重必须是 1-1000 的整数")
    if weight < 1 or weight > 1000:
        raise HTTPException(status_code=400, detail="分流权重必须在 1-1000 之间")
    return weight


def _provider_route_sort_key(mp: ModelProvider) -> tuple:
    channel = loaded_channel(mp)
    return (
        int(mp.priority if mp.priority is not None else 0),
        -_channel_priority_value(channel),
        -_binding_weight_value(mp, channel),
        getattr(channel, "name", "") or "",
        mp.upstream_model or "",
    )


def _discovered_channel_sort_key(ch: dict) -> tuple:
    return (
        -int(ch.get("channel_priority") or 0),
        int(ch.get("fallback_priority") or 0),
        -int(ch.get("channel_weight") or 0),
        ch.get("channel_name") or "",
        ch.get("upstream_model") or ch.get("model_name") or "",
    )


def _freeze_smart_discovery_value(value):
    if isinstance(value, dict):
        return tuple(
            (str(key), _freeze_smart_discovery_value(value[key]))
            for key in sorted(value, key=lambda item: str(item))
        )
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_smart_discovery_value(item) for item in value)
    return value


def _smart_discovery_channel_identity(ch: dict) -> tuple:
    """Identify candidates that are equivalent for public routing/docs purposes."""
    return (
        str(ch.get("channel_id") or "").strip(),
        str(ch.get("upstream_model") or ch.get("model_name") or "").strip(),
        str(ch.get("endpoint_type") or "").strip(),
        str(ch.get("protocol_profile") or "").strip(),
        str(ch.get("pricing_mode") or "").strip(),
        _freeze_smart_discovery_value(ch.get("fixed_parameters") or {}),
        _freeze_smart_discovery_value(ch.get("allowed_parameters") or {}),
    )


def _smart_discovery_channel_preference(ch: dict) -> tuple:
    test_status = str(ch.get("test_status") or "").strip()
    test_rank = 0 if test_status == "ok" else (1 if not test_status else 2)
    return (
        0 if ch.get("is_bound") else 1,
        0 if ch.get("cost_confirmed") else 1,
        test_rank,
        _discovered_channel_sort_key(ch),
        str(ch.get("id") or ch.get("channel_model_id") or ""),
    )


def _dedupe_smart_discovery_channels(channels: list[dict]) -> list[dict]:
    """Collapse duplicate imported channel SKUs without merging distinct fixed specs."""
    best_by_identity: dict[tuple, dict] = {}
    for ch in channels:
        identity = _smart_discovery_channel_identity(ch)
        current = best_by_identity.get(identity)
        if current is None or _smart_discovery_channel_preference(ch) < _smart_discovery_channel_preference(current):
            best_by_identity[identity] = ch
    return list(best_by_identity.values())


def _normalize_smart_discovery_name(name: str | None) -> str:
    """生成智能发现的稳定分组名。"""
    n = str(name or "").strip()
    if "/" in n:
        # 保留最后一段，除非是常见模型名格式（如 BAAI/bge-m3）。
        parts = n.split("/")
        if any(part in ("accounts", "models", "deployments") for part in parts):
            n = parts[-1]
    n = n.lower()
    n = re.sub(r"-\d{4}-?\d{2}-?\d{2}$", "", n)
    n = re.sub(r"-\d{8}$", "", n)
    n = re.sub(r"-(latest|preview|ga|stable|exp|beta|alpha)$", "", n)
    n = re.sub(r"-(v\d+|\d{3,4})$", "", n)
    return n


def _smart_discovery_group_key(channel_model: ChannelModel) -> tuple[str, str | None]:
    """优先使用管理员明确声明的发布建议；为空时兼容原 SKU 聚合。"""
    public_model_key = str(channel_model.public_model_key or "").strip() or None
    return _normalize_smart_discovery_name(public_model_key or channel_model.model_name), public_model_key


def _build_image_test_payload(model_name: str) -> dict:
    payload = {
        "model": model_name,
        "prompt": "a cute cat sitting on a chair",
    }
    if not _uses_minimal_image_test_payload(model_name):
        payload.update({
            "n": 1,
            "size": _preferred_image_test_size(model_name),
        })
    return payload


def _uses_responses_image_api(model_name: str, endpoint_type: str | None = None, category: str | None = None) -> bool:
    return normalize_endpoint_type(endpoint_type, model_name, category) == "responses"


def _build_responses_image_test_payload(model_name: str) -> dict:
    if is_dmx_seedream_image_model(model_name):
        return {
            "model": model_name,
            "input": "a cute cat sitting on a chair",
            "size": "2K",
            "stream": False,
            "output_format": "png",
            "response_format": "url",
            "watermark": False,
        }
    return {
        "model": model_name,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": "a cute cat sitting on a chair"}],
                }
            ]
        },
        "parameters": {
            "n": 1,
            "size": _preferred_image_test_size(model_name),
            "watermark": True,
            "prompt_extend": True,
        },
    }


def _uses_gemini_native_image_api(model_name: str, category: str | None = None) -> bool:
    n = (model_name or "").lower()
    cat = (category or "").lower()
    return cat == "image" and "gemini" in n and "image" in n


def _normalize_gemini_native_base_url(base_url: str) -> str:
    raw = (base_url or "").rstrip("/")
    if raw.endswith("/v1beta"):
        return raw
    if raw.endswith("/v1"):
        return f"{raw[:-3]}/v1beta"
    return f"{raw}/v1beta"


def _build_gemini_native_image_test_payload(prompt: str = "a cute cat sitting on a chair") -> dict:
    return {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {
                "aspectRatio": "1:1",
            },
        },
    }


def _has_gemini_native_image_output(body: dict) -> bool:
    try:
        parts = ((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return any(part.get("inlineData", {}).get("data") for part in parts if isinstance(part, dict))
    except Exception:
        return False


def _detect_timeout_seconds(model_name: str, category: str | None = None) -> float:
    n = (model_name or "").lower()
    cat = (category or "").lower()
    if cat == "image" and "gemini" in n and "image" in n:
        return 120.0
    if cat == "image":
        return 90.0
    return 60.0


def _is_kling_native_image_channel(
    channel: Channel,
    endpoint_type: str | None,
    protocol_profile: str | None = None,
) -> bool:
    provider = str(getattr(channel, "provider", "") or "").strip().lower()
    return (
        endpoint_type in {"responses", "images_generations"}
        and (provider == "kling" or is_kling_image_profile(protocol_profile))
    )


def _kling_probe_auth_error(response) -> str | None:
    if response.status_code in {401, 403}:
        return "HTTP 鉴权被拒绝"
    try:
        payload = response.json()
        detail = str(payload).lower()
    except Exception:
        try:
            detail = (response.text or "").lower()
        except Exception:
            detail = ""
    auth_markers = (
        "unauthor", "authentication", "api key", "apikey", "access key",
        "token", "鉴权", "认证", "密钥",
    )
    return "上游返回鉴权错误" if any(marker in detail for marker in auth_markers) else None


async def _probe_kling_native_image_channel(
    client,
    *,
    base_url: str,
    headers: dict[str, str],
    upstream_model: str,
) -> None:
    """用必定无效的请求校验可灵路径与鉴权，绝不创建收费图片任务。"""
    response = await client.post(
        f"{base_url}/v1/images/generations",
        headers=headers,
        json={"model_name": upstream_model, "n": 0},
    )
    auth_error = _kling_probe_auth_error(response)
    if auth_error:
        raise ValueError(f"可灵渠道{auth_error}")
    if response.status_code >= 500:
        response.raise_for_status()
    if response.status_code in {400, 422}:
        return
    if response.status_code >= 400:
        response.raise_for_status()
    raise RuntimeError("可灵安全测试收到异常成功响应，未将其标记为可用；请检查上游请求规则")


def _describe_test_exception(exc: Exception) -> str:
    import httpx

    if isinstance(exc, httpx.ReadTimeout):
        return "上游响应超时"
    if isinstance(exc, httpx.ConnectTimeout):
        return "连接上游超时"
    if isinstance(exc, httpx.TimeoutException):
        return "请求超时"
    if isinstance(exc, httpx.HTTPStatusError):
        resp = exc.response
        detail = ""
        try:
            payload = resp.json()
            if isinstance(payload, dict):
                error = payload.get("error")
                if isinstance(error, dict):
                    detail = str(error.get("message") or error.get("code") or "").strip()
                elif error:
                    detail = str(error).strip()
                detail = detail or str(payload.get("message") or payload.get("detail") or "").strip()
        except Exception:
            try:
                detail = (resp.text or "").strip()
            except httpx.ResponseNotRead:
                detail = ""

        reason = resp.reason_phrase or ""
        text = f"HTTP {resp.status_code} {reason}".strip()
        if detail:
            text = f"{text}: {detail}"
        return text[:200]

    text = str(exc).strip()
    return text[:200] if text else exc.__class__.__name__


def _default_test_payload(model_name: str, category: str, endpoint_type: str | None = None) -> dict:
    resolved_endpoint = normalize_endpoint_type(endpoint_type, model_name, category)
    if category == "embedding":
        return {"body": {"model": model_name, "input": "hello"}}
    if category == "image":
        if _uses_gemini_native_image_api(model_name, category):
            return {"body": _build_gemini_native_image_test_payload(), "success_type": "image_inline"}
        if _uses_responses_image_api(model_name, resolved_endpoint, category):
            return {"body": _build_responses_image_test_payload(model_name), "success_type": "image_response"}
        return {"body": _build_image_test_payload(model_name), "success_type": "image_response"}
    if category == "tts":
        return {"body": {"model": model_name, "input": "hello", "voice": "alloy"}}
    if category == "video":
        return {"body": _build_video_test_payload(model_name)}
    if category == "rerank":
        return {"body": {"model": model_name, "query": "hello", "documents": ["hi", "world"]}}
    # 思考模型 5 个 token 会被思考耗尽，正文为空，重新检测永远失败
    return {"body": {"model": model_name, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 512}}


def _build_video_test_payload(model_name: str, protocol_profile: str | None = None) -> dict:
    from app.api.v1.responses import _build_video_request

    return _build_video_request(
        {
            "model": model_name,
            "input": {"prompt": "A short cinematic test video of a cat walking forward"},
            "parameters": {
                "size": "1280*720",
                "duration": 5,
                "watermark": True,
            },
        },
        model_name,
        protocol_profile,
    )


def _has_video_submit_output(payload: dict | None) -> bool:
    if not isinstance(payload, dict):
        return False
    if payload.get("id") or payload.get("request_id"):
        return True
    output = payload.get("output")
    return isinstance(output, list) and len(output) > 0


async def _run_channel_model_probe(
    client,
    channel: Channel,
    upstream_model: str,
    category: str,
    endpoint_type: str | None = None,
    test_payload: dict | None = None,
    protocol_profile: str | None = None,
):
    import httpx

    base_url = channel.base_url.rstrip("/")
    resolved_endpoint = normalize_endpoint_type(endpoint_type, upstream_model, category)
    custom = test_payload or {}
    url = (custom.get("url") or "").strip()
    method = (custom.get("method") or "POST").upper()
    body = custom.get("body")
    success_type = (custom.get("success_type") or "").strip()

    headers = {"Content-Type": "application/json"}
    auth_mode = (custom.get("auth_mode") or "").strip()
    if auth_mode == "x-goog-api-key" or "/v1beta/models/" in url:
        headers.update(api_key_headers("x-goog-api-key", channel.api_key, content_type=None))
    else:
        headers.update(bearer_auth_headers(channel.api_key, content_type=None))
    extra_headers = custom.get("headers") or {}
    if isinstance(extra_headers, dict):
        headers.update({str(k): str(v) for k, v in extra_headers.items() if v is not None})

    if not url:
        if category == "embedding":
            url = f"{base_url}/embeddings"
        elif category == "video":
            url = f"{base_url}/responses"
        elif category == "image":
            if _is_kling_native_image_channel(channel, resolved_endpoint, protocol_profile):
                await _probe_kling_native_image_channel(
                    client,
                    base_url=base_url,
                    headers=bearer_auth_headers(channel.api_key),
                    upstream_model=upstream_model,
                )
                return None
            if _uses_gemini_native_image_api(upstream_model, category):
                url = f"{_normalize_gemini_native_base_url(base_url)}/models/{upstream_model}:generateContent"
                headers.pop("Authorization", None)
                headers.update(api_key_headers("x-goog-api-key", channel.api_key, content_type=None))
                success_type = success_type or "image_inline"
            elif _uses_responses_image_api(upstream_model, resolved_endpoint, category):
                url = f"{base_url}/responses"
                success_type = success_type or "image_response"
            else:
                url = f"{base_url}/images/generations"
                success_type = success_type or "image_response"
        elif category == "tts":
            url = f"{base_url}/audio/speech"
        elif category == "rerank":
            url = f"{base_url}/rerank"
        else:
            url = f"{base_url}/chat/completions"

    if body is None:
        if category == "video":
            body = _build_video_test_payload(upstream_model, protocol_profile)
        else:
            body = _default_test_payload(upstream_model, category, endpoint_type).get("body")
        if not success_type:
            success_type = _default_test_payload(upstream_model, category, endpoint_type).get("success_type", "")
    resp = await client.request(method, url, headers=headers, json=body)
    resp.raise_for_status()
    if category == "image":
        payload = resp.json()
        has_image = bool(payload.get("data")) or bool(payload.get("output")) or _has_gemini_native_image_output(payload)
        if success_type in ("image_inline", "image_response", "") and not has_image:
            raise Exception("图片响应中未返回图片数据")
    if category == "video":
        payload = resp.json()
        if not _has_video_submit_output(payload):
            raise Exception("视频提交响应中未返回任务标识")
    return resp


def _resolve_protocol(data: dict, model_name: str, category: str) -> tuple[str, str]:
    endpoint_type = normalize_endpoint_type(data.get("endpoint_type"), model_name, category)
    protocol_profile = data.get("protocol_profile") or infer_protocol_profile(model_name, category, endpoint_type)
    return endpoint_type, protocol_profile


def _public_contract_kwargs(data: dict, channel_model: ChannelModel | None = None) -> dict:
    """创建发布模型时快照其对外契约。

    优先使用管理员显式值；智能发布未填写时，从选中的首个渠道 SKU 复制一次。
    之后渠道成本、路由优先级或首选渠道变更都不会修改对外 API。
    """
    profile = data.get("contract_profile")
    if profile is None and channel_model is not None:
        profile = public_contract_profile_for_upstream_profile(channel_model.protocol_profile)
    if profile is None:
        profile = data.get("protocol_profile")
    fixed = data.get("contract_fixed_parameters")
    if fixed is None and channel_model is not None:
        fixed = channel_model.fixed_parameters
    allowed = data.get("contract_allowed_parameters")
    if allowed is None and channel_model is not None:
        allowed = channel_model.allowed_parameters
    return {
        "contract_profile": str(profile or "").strip() or None,
        "contract_version": str(data.get("contract_version") or "v1").strip() or "v1",
        "contract_fixed_parameters": fixed if isinstance(fixed, dict) else None,
        "contract_allowed_parameters": allowed if isinstance(allowed, dict) else None,
    }


def _ensure_binding_matches_public_contract(pm: PublishedModel, channel_model: ChannelModel | None) -> None:
    if channel_model is None:
        return
    if (
        pm.contract_profile is None
        and pm.contract_fixed_parameters is None
        and pm.contract_allowed_parameters is None
        and not list(pm.__dict__.get("providers") or [])
    ):
        # 为尚未拥有任何绑定的旧发布模型补上第一份稳定契约；后续绑定只能
        # 选择相同契约的 SKU，避免“先绑定谁就决定用户文档”的隐式行为。
        for key, value in _public_contract_kwargs({}, channel_model).items():
            setattr(pm, key, value)
    if not provider_matches_public_contract(pm, channel_model):
        expected = contract_profile_for_model(pm)
        actual = str(channel_model.protocol_profile or "")
        raise HTTPException(
            status_code=422,
            detail=(
                f"渠道 SKU 不能绑定到已发布模型：模型调用规范为“{public_contract_label(expected)}”，"
                f"该渠道的上游适配方式为“{upstream_adapter_label(actual)}”，"
                "或其固定/可调规格与模型调用规范不一致"
            ),
        )


def _ensure_channel_model_ready_for_release(channel_model: ChannelModel | None) -> None:
    """发布页精确绑定 SKU 时，要求这条 SKU 已完成接入确认。"""
    if channel_model is None:
        return
    if not str(channel_model.protocol_profile or "").strip():
        raise HTTPException(
            status_code=422,
            detail="渠道 SKU 缺少上游实现方式，请先在供应商模型中确认平台能力和上游实现方式",
        )
    if str(channel_model.price_source or "").strip().lower() != "manual":
        raise HTTPException(
            status_code=422,
            detail="渠道 SKU 缺少人工确认成本，请先编辑该 SKU 并按实际结算口径保存成本",
        )
    if str(channel_model.test_status or "").strip().lower() != "ok":
        raise HTTPException(
            status_code=422,
            detail="渠道 SKU 尚未测试通过，请先在供应商模型列表中完成调用测试",
        )


async def _resolve_channel_model_binding(
    db: AsyncSession,
    *,
    channel_id: str,
    channel_model_id: str | None,
) -> ChannelModel | None:
    """读取一个精确的渠道 SKU；未传 ID 时保留旧版名称绑定兼容。"""
    if not channel_model_id:
        return None
    result = await db.execute(
        select(ChannelModel).where(
            ChannelModel.id == channel_model_id,
            ChannelModel.channel_id == channel_id,
        )
    )
    channel_model = result.scalar_one_or_none()
    if not channel_model:
        raise HTTPException(status_code=404, detail="渠道 SKU 不存在或不属于所选供应商")
    if not channel_model.is_active:
        raise HTTPException(status_code=409, detail="渠道 SKU 已停用，不能发布或绑定")
    return channel_model


def _build_pricing_kwargs(data: dict, category: str) -> dict:
    markup_ratio = _default_markup_ratio(data)
    input_price = _float_value(data, "input_price")
    output_price = _float_value(data, "output_price")
    price_per_request = _float_value(data, "price_per_request")
    price_cap_input = _float_value(data, "price_cap_input")
    price_cap_output = _float_value(data, "price_cap_output")
    price_cap_request = _float_value(data, "price_cap_request")
    cap_input = _float_value(data, "cap_input", price_cap_input)
    cap_output = _float_value(data, "cap_output", price_cap_output)
    cap_per_request = _float_value(data, "cap_per_request", price_cap_request)
    cap_per_second = _float_value(data, "cap_per_second")
    price_source_cost = data.get("price_source_cost")
    price_source_cap = data.get("price_source_cap")
    pricing_mode = _infer_pricing_mode(category, data)

    if not price_source_cap and (cap_input > 0 or cap_output > 0 or cap_per_request > 0 or cap_per_second > 0):
        price_source_cap = "manual"

    pricing = {
        "input_price": input_price,
        "output_price": output_price,
        "price_per_request": price_per_request,
        "price_cap_input": price_cap_input,
        "price_cap_output": price_cap_output,
        "price_cap_request": price_cap_request,
        "cost_input": _float_value(data, "cost_input", input_price),
        "cost_output": _float_value(data, "cost_output", output_price),
        "cost_cache_creation": _float_value(data, "cost_cache_creation"),
        "cost_cache_read": _float_value(data, "cost_cache_read"),
        "cost_per_request": _float_value(data, "cost_per_request", price_per_request),
        "cost_per_second": _float_value(data, "cost_per_second"),
        "cap_input": cap_input,
        "cap_output": cap_output,
        "cap_cache_creation": _float_value(data, "cap_cache_creation"),
        "cap_cache_read": _float_value(data, "cap_cache_read"),
        "cap_per_request": cap_per_request,
        "cap_per_second": cap_per_second,
        "sale_input": _float_value(data, "sale_input", input_price),
        "sale_output": _float_value(data, "sale_output", output_price),
        "sale_cache_creation": _float_value(data, "sale_cache_creation"),
        "sale_cache_read": _float_value(data, "sale_cache_read"),
        "sale_per_request": _float_value(data, "sale_per_request", price_per_request),
        "sale_per_second": _float_value(data, "sale_per_second"),
        "markup_ratio": markup_ratio,
        "pricing_mode": pricing_mode,
        "pricing_rules": data.get("pricing_rules"),
        "price_source_cost": price_source_cost,
        "price_source_cap": price_source_cap,
        "price_updated_at": data.get("price_updated_at") or now_shanghai(),
        **_limited_sale_kwargs(data, pricing_mode),
    }
    pricing["distribution_commission_cap_rate"] = _distribution_commission_cap_rate(data, pricing)
    return pricing


# ── 发布前可用性检测 ──

_detect_model_category = _guess_category  # 统一使用 _guess_category


async def _pre_publish_check(
    channel: Channel,
    upstream_model: str,
    endpoint_type: str | None = None,
    protocol_profile: str | None = None,
) -> dict:
    """发布前检测模型是否可用，返回 {"ok": bool, "latency_ms": int, "error": str|None}"""
    import httpx
    from app.providers import get_provider

    # Vidu 原生媒体的提交接口会创建并消耗任务，不能拿它做“检测”。改为调用
    # 官方积分接口：同一 Token 鉴权、无计费副作用，且能明确发现 401 / 失效密钥。
    # 这也避免将 Vidu 文生图误按 OpenAI /images/generations 探测。
    if is_vidu_media_profile(protocol_profile):
        start = time.time()
        balance = await query_upstream_balance(channel)
        latency = int((time.time() - start) * 1000)
        if balance.get("status") != "ok":
            return {
                "ok": False,
                "latency_ms": latency,
                "error": str(balance.get("message") or "Vidu 凭证检测失败"),
            }
        return {
            "ok": True,
            "latency_ms": latency,
            "error": None,
            "note": "已通过 Vidu 官方积分接口完成无计费凭证检测",
        }

    category = _runtime_category_for_probe(upstream_model, endpoint_type, protocol_profile)
    resolved_endpoint = normalize_endpoint_type(endpoint_type, upstream_model, category)
    base_url = channel.base_url.rstrip("/")
    headers = bearer_auth_headers(channel.api_key)
    gemini_native_base = _normalize_gemini_native_base_url(base_url)
    gemini_native_headers = api_key_headers("x-goog-api-key", channel.api_key)
    timeout_seconds = _detect_timeout_seconds(upstream_model, category)

    start = time.time()
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            if category == "embedding":
                resp = await client.post(f"{base_url}/embeddings", headers=headers,
                    json={"model": upstream_model, "input": "hello"})
                resp.raise_for_status()
            elif category == "image":
                if _is_kling_native_image_channel(channel, resolved_endpoint, protocol_profile):
                    await _probe_kling_native_image_channel(
                        client,
                        base_url=base_url,
                        headers=headers,
                        upstream_model=upstream_model,
                    )
                    latency = int((time.time() - start) * 1000)
                    return {
                        "ok": True,
                        "latency_ms": latency,
                        "error": None,
                        "note": "已通过 Kling 原厂图片安全参数校验完成无计费检测",
                    }
                if _uses_gemini_native_image_api(upstream_model, category):
                    resp = await client.post(
                        f"{gemini_native_base}/models/{upstream_model}:generateContent",
                        headers=gemini_native_headers,
                        json=_build_gemini_native_image_test_payload(),
                    )
                elif _uses_responses_image_api(upstream_model, resolved_endpoint, category):
                    resp = await client.post(f"{base_url}/responses", headers=headers,
                        json=_build_responses_image_test_payload(upstream_model))
                else:
                    resp = await client.post(f"{base_url}/images/generations", headers=headers,
                        json=_build_image_test_payload(upstream_model))
                resp.raise_for_status()
                if _uses_gemini_native_image_api(upstream_model, category) and not _has_gemini_native_image_output(resp.json()):
                    raise Exception("Gemini 图片响应中未返回图片数据")
            elif category == "tts":
                resp = await client.post(f"{base_url}/audio/speech", headers=headers,
                    json={"model": upstream_model, "input": "hello", "voice": "alloy"})
                if resp.status_code >= 400:
                    raise Exception(f"HTTP {resp.status_code}")
            elif category == "video":
                await _run_channel_model_probe(
                    client,
                    channel,
                    upstream_model,
                    category,
                    endpoint_type,
                    {"body": _build_video_test_payload(upstream_model, protocol_profile)},
                    protocol_profile,
                )
            elif category == "transcribe":
                # 语音转文字依赖文件上传，这里仍跳过自动检测
                return {"ok": True, "latency_ms": 0, "error": None}
            elif category == "rerank":
                resp = await client.post(f"{base_url}/rerank", headers=headers,
                    json={"model": upstream_model, "query": "hello", "documents": ["hi", "world"]})
                resp.raise_for_status()
            else:
                # chat 模型：构造一个临时 ChannelModel 对象给 provider
                from app.models.channel import ChannelModel
                cm = ChannelModel(
                    id="temp", channel_id=channel.id, model_name=upstream_model,
                    upstream_model=upstream_model, is_active=True)
                provider = get_provider(channel, cm)
                await provider.chat_completions({
                    "model": upstream_model,
                    "messages": [{"role": "user", "content": "hi"}],
                    # 思考模型需要为思考预留 token，否则探活必然返回空正文
                    "max_tokens": 512,
                })
        latency = int((time.time() - start) * 1000)
        return {"ok": True, "latency_ms": latency, "error": None}
    except Exception as e:
        latency = int((time.time() - start) * 1000)
        return {"ok": False, "latency_ms": latency, "error": _describe_test_exception(e)}


# ── 模型 CRUD ──

@router.get("")
async def list_published_models(
    published_only: bool = Query(False, description="仅显示已发布"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取所有模型列表（含渠道数和状态）"""
    from sqlalchemy.orm import selectinload as sil
    query = select(PublishedModel).options(
        sil(PublishedModel.providers).selectinload(ModelProvider.channel).selectinload(Channel.models)
    ).order_by(PublishedModel.model_id)

    if published_only:
        query = query.where(PublishedModel.is_published == True)

    result = await db.execute(query)
    models = result.scalars().all()

    return json_safe_value([_model_to_dict(pm) for pm in models])


@router.get("/export")
async def export_published_models(
    published_only: bool = Query(True, description="仅导出已发布模型"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """导出已发布模型价格明细 CSV，Excel 可直接打开。"""
    query = (
        select(PublishedModel)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
            .selectinload(Channel.models)
        )
        .order_by(PublishedModel.model_id)
    )
    if published_only:
        query = query.where(PublishedModel.is_published == True)

    result = await db.execute(query)
    models = result.scalars().all()
    rows = [_model_to_dict(pm) for pm in models]

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([label for _key, label in EXPORT_COLUMNS])
    for row in rows:
        values = []
        for key, _label in EXPORT_COLUMNS:
            value = row.get(key)
            if isinstance(value, list):
                value = ", ".join(str(item) for item in value)
            elif isinstance(value, bool):
                value = "是" if value else "否"
            elif value is None:
                value = ""
            values.append(value)
        writer.writerow(values)

    output.seek(0)
    filename = f"published_models_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export")
async def export_published_models(
    published_only: bool = Query(True, description="仅导出已发布模型"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """导出已发布模型价格明细 CSV，Excel 可直接打开。"""
    query = (
        select(PublishedModel)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
            .selectinload(Channel.models)
        )
        .order_by(PublishedModel.model_id)
    )
    if published_only:
        query = query.where(PublishedModel.is_published == True)

    result = await db.execute(query)
    models = result.scalars().all()
    rows = [_model_to_dict(pm) for pm in models]

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([label for _key, label in EXPORT_COLUMNS])
    for row in rows:
        values = []
        for key, _label in EXPORT_COLUMNS:
            value = row.get(key)
            if isinstance(value, list):
                value = ", ".join(str(item) for item in value)
            elif isinstance(value, bool):
                value = "是" if value else "否"
            elif value is None:
                value = ""
            values.append(value)
        writer.writerow(values)

    output.seek(0)
    filename = f"published_models_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("")
async def create_published_model(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """创建新的对外模型"""
    model_id = data.get("model_id", "").strip()
    if not model_id:
        raise HTTPException(status_code=400, detail="model_id 不能为空")

    # 检查重复
    existing = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"模型 {model_id} 已存在")

    pm = PublishedModel(
        id=str(uuid.uuid4()),
        model_id=model_id,
        display_name=data.get("display_name", model_id),
        description=data.get("description"),
        category=data.get("category", "chat"),
        context_length=data.get("context_length", 8000),
        is_published=data.get("is_published", False),
        is_hot=bool(data.get("is_hot", False)),
        **_public_contract_kwargs(data),
        **_build_pricing_kwargs(data, data.get("category", "chat")),
    )
    db.add(pm)
    await db.flush()
    invalidate_channel_cache()

    return {"id": pm.id, "model_id": pm.model_id, "message": "创建成功"}


# ── 固定路径路由（必须在 {model_id:path} 之前注册）──

@router.get("/pending-pool")
async def get_pending_pool(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取待发布池：渠道库存中尚未绑定到任何发布模型的上游模型"""
    from app.models.channel import Channel, ChannelModel

    # 新绑定按渠道 SKU ID 识别；历史绑定才使用 channel + upstream 的兼容键。
    mp_result = await db.execute(
        select(ModelProvider.channel_id, ModelProvider.upstream_model, ModelProvider.channel_model_id)
    )
    bound_sku_ids = {row[2] for row in mp_result.all() if row[2]}
    mp_result = await db.execute(
        select(ModelProvider.channel_id, ModelProvider.upstream_model)
        .where(ModelProvider.channel_model_id.is_(None))
    )
    legacy_bound_pairs = {(row[0], row[1]) for row in mp_result.all()}

    # 获取所有活跃渠道模型
    cm_result = await db.execute(
        select(ChannelModel)
        .join(Channel)
        .where(ChannelModel.is_active == True, Channel.is_active == True)
        .options(selectinload(ChannelModel.channel))
    )
    all_cms = cm_result.scalars().all()

    # 按 upstream_model 聚合未绑定的
    pool: dict[str, dict] = {}
    for cm in all_cms:
        channel = loaded_channel(cm)
        if channel is None:
            continue
        if cm.id in bound_sku_ids or (cm.channel_id, cm.upstream_model) in legacy_bound_pairs:
            continue
        key = cm.model_name  # 用渠道的 model_name 作为分组 key
        if key not in pool:
            pool[key] = {
                "model_name": key,
                "channels": [],
                "input_price": cm.input_price,
                "output_price": cm.output_price,
            }
        pool[key]["channels"].append({
            "channel_model_id": cm.id,
            "channel_id": cm.channel_id,
            "channel_name": channel.name,
            "provider": channel.provider,
            "channel_priority": channel.priority,
            "channel_weight": channel.weight,
            "fallback_priority": cm.fallback_priority,
            "upstream_model": cm.upstream_model,
        })
        pool[key]["input_price"] = max(pool[key]["input_price"], cm.input_price)
        pool[key]["output_price"] = max(pool[key]["output_price"], cm.output_price)

    # 获取已发布模型列表（供前端选择绑定目标）
    published_result = await db.execute(
        select(PublishedModel.model_id).where(PublishedModel.is_published == True).order_by(PublishedModel.model_id)
    )
    published_list = [r[0] for r in published_result.all()]
    for item in pool.values():
        item["channels"].sort(key=_discovered_channel_sort_key)

    return json_safe_value({
        "total": len(pool),
        "models": sorted(pool.values(), key=lambda x: x["model_name"]),
        "published_models": published_list,
    })


@router.get("/smart-discover")
async def smart_discover(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """智能发现：汇总全渠道模型，智能聚合相同/极相近的模型

    聚合策略：
    1. 管理员填写建议发布模型名时，优先按该名称归组
    2. 未填写时：同名模型自动归组（如 gpt-4o 在渠道A 和渠道B）
    3. 模糊匹配：去掉日期后缀(-2024-11-20)、版本后缀(-latest)、
       provider 前缀(openai/, accounts/fireworks/)等，计算规范名
    4. 同一规范名下的所有变体聚合为一组，推荐统一对外名
    """
    def _infer_context_length(name: str) -> int:
        n = name.lower()
        if "claude" in n: return 200000
        if any(k in n for k in ("gpt-4", "gpt-5", "grok-4")): return 128000
        if "gemini" in n: return 128000
        if "grok-3" in n: return 131072
        if "deepseek" in n: return 64000
        if "glm" in n: return 128000
        if "128k" in n: return 128000
        if "32k" in n: return 32000
        return 8000

    # 1. 获取所有活跃渠道的模型
    cm_result = await db.execute(
        select(ChannelModel)
        .join(Channel)
        .where(Channel.is_active == True, ChannelModel.is_active == True)
        .options(selectinload(ChannelModel.channel))
    )
    all_cms = cm_result.scalars().all()

    # 2. 获取已发布模型和绑定信息
    pm_result = await db.execute(select(PublishedModel))
    published_map = {pm.model_id: pm for pm in pm_result.scalars().all()}

    mp_result = await db.execute(
        select(ModelProvider).options(selectinload(ModelProvider.published_model))
    )
    bound_sku_map: dict[str, str] = {}
    legacy_bound_map: dict[tuple, str] = {}
    for mp in mp_result.scalars().all():
        if mp.published_model:
            if mp.channel_model_id:
                bound_sku_map[mp.channel_model_id] = mp.published_model.model_id
            else:
                legacy_bound_map[(mp.channel_id, mp.upstream_model)] = mp.published_model.model_id

    # 3. 按规范名聚合
    groups: dict[str, dict] = {}
    for cm in all_cms:
        channel = loaded_channel(cm)
        if channel is None:
            continue
        norm, public_model_key = _smart_discovery_group_key(cm)
        channel_category, category_rank = _smart_discovery_category_signal(cm, norm)
        if norm not in groups:
            groups[norm] = {
                "normalized_name": norm,
                "suggested_name": public_model_key or norm,
                "public_model_key": public_model_key,
                "category": channel_category,
                "_category_rank": category_rank,
                "context_length": _infer_context_length(norm),
                "variants": [],   # 所有变体名
                "channels": [],
                "is_published": False,
                "published_as": None,
                "channel_count": 0,
            }
        elif public_model_key and not groups[norm]["public_model_key"]:
            # 显式建议名与旧的 SKU 归一化名碰巧相同，仍应优先展示显式语义。
            groups[norm]["public_model_key"] = public_model_key
            groups[norm]["suggested_name"] = public_model_key
        if category_rank > groups[norm].get("_category_rank", 0):
            groups[norm]["category"] = channel_category
            groups[norm]["_category_rank"] = category_rank

        bound_to = bound_sku_map.get(cm.id) or legacy_bound_map.get((cm.channel_id, cm.upstream_model))
        is_bound = bound_to is not None
        # 智能发布弹窗直接使用此处的渠道模型快照。必须把完整计费口径和
        # 成本来源一起带出，否则已在渠道侧人工确认的按次/按秒模型会在
        # 发布页被误显示为“待确认”。
        price_source = str(cm.price_source or "").strip().lower()
        groups[norm]["channels"].append({
            "id": cm.id,
            "channel_model_id": cm.id,
            "channel_id": cm.channel_id,
            "channel_name": channel.name,
            "provider": channel.provider,
            "channel_status": channel.status,
            "channel_priority": channel.priority,
            "channel_weight": channel.weight,
            "fallback_priority": cm.fallback_priority,
            "upstream_model": cm.upstream_model,
            "model_name": cm.model_name,  # 原始名
            "public_model_key": public_model_key,
            "input_price": cm.input_price,
            "output_price": cm.output_price,
            "cache_creation_price": cm.cache_creation_price,
            "cache_read_price": cm.cache_read_price,
            "price_per_request": cm.price_per_request,
            "price_per_second": cm.price_per_second,
            "pricing_mode": cm.pricing_mode,
            "price_source": price_source or None,
            "cost_confirmed": price_source == "manual",
            "endpoint_type": cm.endpoint_type or infer_endpoint_type(cm.upstream_model, groups[norm]["category"]),
            "protocol_profile": cm.protocol_profile or infer_protocol_profile(
                cm.upstream_model,
                groups[norm]["category"],
                cm.endpoint_type,
            ),
            # 发布模型的用户调用规范从选中的 SKU 复制为稳定快照；前端需要
            # 这两项在发布前展示固定规格和可调参数，不能只拿到上游模型名。
            "fixed_parameters": cm.fixed_parameters or {},
            "allowed_parameters": cm.allowed_parameters or {},
            "is_bound": is_bound,
            # 持久化的检测结果
            "test_status": cm.test_status,
            "test_latency_ms": cm.test_latency_ms,
            "test_error": cm.test_error,
            "tested_at": cm.tested_at.isoformat() if cm.tested_at else None,
            "test_payload": cm.test_payload,
            "bound_to": bound_to,
        })
        if cm.model_name not in groups[norm]["variants"]:
            groups[norm]["variants"].append(cm.model_name)

    # 4. 后处理每个组
    for norm, g in groups.items():
        g["channels"] = _dedupe_smart_discovery_channels(g["channels"])
        g["channel_count"] = len(set(ch["channel_id"] for ch in g["channels"]))
        # 显式建议名优先；未填写时保留历史的最短 SKU 变体规则。
        if not g["public_model_key"]:
            g["suggested_name"] = min(g["variants"], key=len)
        # 检查是否已发布（显式建议名或任一变体名已发布）。
        published_candidates = ([g["public_model_key"]] if g["public_model_key"] else []) + g["variants"]
        for v in published_candidates:
            if v in published_map:
                g["is_published"] = True
                g["published_as"] = v
                break
        # 检查绑定是否完整（是否所有渠道都已绑定）
        all_bound = all(ch["is_bound"] for ch in g["channels"])
        g["all_bound"] = all_bound
        # 渠道展示和默认发布顺序对齐调度规则中的渠道优先级。
        g["channels"].sort(key=_discovered_channel_sort_key)
        g.pop("_category_rank", None)

    # 5. 排序：多渠道在前 → 未发布在前 → 按名字
    result = sorted(
        groups.values(),
        key=lambda x: (x["is_published"], -x["channel_count"], x["suggested_name"]),
    )

    published_list = sorted(published_map.keys())

    return json_safe_value({
        "total": len(result),
        "unpublished": sum(1 for m in result if not m["is_published"]),
        "published": sum(1 for m in result if m["is_published"]),
        "multi_channel": sum(1 for m in result if m["channel_count"] > 1),
        "models": result,
        "published_models": published_list,
    })


@router.post("/smart-test")
async def smart_test_channel_model(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """在发现阶段测试渠道模型可用性（不需要先发布）

    Body: { "channel_id": "xxx", "channel_model_id": "sku-id", "upstream_model": "gpt-4o" }
    """
    from app.models.channel import Channel, ChannelModel
    from app.providers import get_provider

    channel_id = data.get("channel_id")
    upstream_model = data.get("upstream_model")
    if not channel_id or not upstream_model:
        raise HTTPException(status_code=400, detail="channel_id 和 upstream_model 必填")

    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).options(selectinload(Channel.models))
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    # 新版按 SKU 精确检测；同一上游模型存在多个分辨率/规格时，不能再只按
    # upstream_model 找“第一条”，否则检测状态会写错到另一个 SKU。
    channel_model_id = str(data.get("channel_model_id") or "").strip()
    cm = next((m for m in channel.models if m.id == channel_model_id), None) if channel_model_id else None
    if channel_model_id and cm is None:
        raise HTTPException(status_code=404, detail="指定的渠道 SKU 不存在")
    # 找到对应的 ChannelModel（旧调用未传 SKU 时兼容原逻辑）
    if cm is None:
        cm = next((m for m in channel.models if m.upstream_model == upstream_model), None)
    if not cm:
        # 如果没找到精确匹配，用 model_name 匹配
        cm = next((m for m in channel.models if m.model_name == upstream_model), None)
    if not cm:
        raise HTTPException(status_code=404, detail=f"渠道 {channel.name} 中未找到模型 {upstream_model}")

    provider = get_provider(channel, cm)
    category = _smart_discovery_category_for_channel_model(cm, upstream_model)
    endpoint_type = normalize_endpoint_type(cm.endpoint_type, upstream_model, category)

    dt = datetime
    import httpx
    now = now_shanghai()
    timeout_seconds = _detect_timeout_seconds(upstream_model, category)
    start = time.time()
    try:
        if is_vidu_media_profile(cm.protocol_profile):
            check = await _pre_publish_check(channel, upstream_model, endpoint_type, cm.protocol_profile)
            if not check["ok"]:
                raise RuntimeError(check["error"] or "Vidu 凭证检测失败")
            latency = int((time.time() - start) * 1000)
            cm.test_status = "ok"; cm.test_latency_ms = latency; cm.test_error = None; cm.tested_at = now
            await db.commit()
            return {
                "status": "ok", "latency_ms": latency, "model": upstream_model,
                "channel": channel.name, "note": check.get("note"),
            }
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            if category in ("transcribe", "video"):
                # 异步任务类/视频模型无法通过 chat/completions 检测，直接放行
                latency = int((time.time() - start) * 1000)
                cm.test_status = "ok"; cm.test_latency_ms = latency; cm.test_error = None; cm.tested_at = now
                await db.commit()
                return {"status": "ok", "latency_ms": latency, "model": upstream_model, "channel": channel.name,
                        "note": f"{category} 模型跳过自动检测，标记为可用"}
            else:
                await _run_channel_model_probe(
                    client,
                    channel,
                    upstream_model,
                    category,
                    endpoint_type,
                    data.get("test_payload") if isinstance(data.get("test_payload"), dict) else None,
                    cm.protocol_profile,
                )
        latency = int((time.time() - start) * 1000)
        cm.test_status = "ok"; cm.test_latency_ms = latency; cm.test_error = None; cm.tested_at = now
        await db.commit()
        return {"status": "ok", "latency_ms": latency, "model": upstream_model, "channel": channel.name}
    except Exception as e:
        latency = int((time.time() - start) * 1000)
        err_msg = _describe_test_exception(e)
        cm.test_status = "error"; cm.test_latency_ms = latency; cm.test_error = err_msg; cm.tested_at = now
        await db.commit()
        return {"status": "error", "latency_ms": latency, "model": upstream_model, "channel": channel.name,
                "error": err_msg}


@router.post("/smart-test-config")
async def save_smart_test_config(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    channel_id = data.get("channel_id")
    upstream_model = data.get("upstream_model")
    test_payload = data.get("test_payload")
    if not channel_id or not upstream_model:
        raise HTTPException(status_code=400, detail="channel_id 和 upstream_model 必填")
    if test_payload is not None and not isinstance(test_payload, dict):
        raise HTTPException(status_code=400, detail="test_payload 必须是对象")

    result = await db.execute(
        select(ChannelModel)
        .where(ChannelModel.channel_id == channel_id, ChannelModel.upstream_model == upstream_model)
        .limit(1)
    )
    cm = result.scalar_one_or_none()
    if not cm:
        raise HTTPException(status_code=404, detail="渠道模型不存在")

    cm.test_payload = test_payload or None
    await db.commit()
    return {"success": True, "test_payload": cm.test_payload}


@router.post("/smart-publish")
async def smart_publish(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """智能发布：确认并发布单个模型，自动绑定所有渠道

    Body: {
        "model_name": "gpt-4o",
        "model_id": "gpt-4o",           # 对外模型名，可自定义
        "category": "chat",
        "context_length": 128000,
        "input_price": 2.5,
        "output_price": 10.0,
        "channels": [                    # 要绑定的渠道列表
            {"channel_id": "xxx", "upstream_model": "gpt-4o", "priority": 0},
            ...
        ]
    }
    """
    from app.models.channel import Channel, ChannelModel
    from app.core.cache import invalidate_channel_cache

    model_id = data.get("model_id", "").strip()
    if not model_id:
        raise HTTPException(status_code=400, detail="model_id 不能为空")

    channels = data.get("channels", [])
    if not channels:
        raise HTTPException(status_code=400, detail="至少选择一个渠道")

    # 发布前检测：至少有一个渠道可用才允许发布
    has_available = False
    check_errors = []
    contract_source: ChannelModel | None = None
    for ch_info in channels:
        ch_result = await db.execute(select(Channel).where(Channel.id == ch_info.get("channel_id")))
        ch = ch_result.scalar_one_or_none()
        if not ch:
            continue
        channel_model = await _resolve_channel_model_binding(
            db,
            channel_id=ch.id,
            channel_model_id=ch_info.get("channel_model_id"),
        )
        _ensure_channel_model_ready_for_release(channel_model)
        if contract_source is None and channel_model is not None:
            contract_source = channel_model
        upstream = channel_model.upstream_model if channel_model else ch_info.get("upstream_model", model_id)
        endpoint_type = channel_model.endpoint_type if channel_model else ch_info.get("endpoint_type")
        protocol_profile = channel_model.protocol_profile if channel_model else ch_info.get("protocol_profile")
        result = await _pre_publish_check(ch, upstream, endpoint_type, protocol_profile)
        if result["ok"]:
            has_available = True
            break
        check_errors.append(f"{ch.name}/{upstream}: {result['error']}")
    if not has_available:
        raise HTTPException(status_code=400, detail=f"所有渠道检测均失败，无法发布。错误: {'; '.join(check_errors)}")

    # 检查是否已存在
    existing = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"模型 {model_id} 已存在")

    # 创建 PublishedModel — 发布前已检测通过，直接标记为可用

    pm = PublishedModel(
        id=str(uuid.uuid4()),
        model_id=model_id,
        display_name=data.get("display_name", model_id),
        description=data.get("description"),
        category=data.get("category", "chat"),
        context_length=data.get("context_length", 8000),
        is_published=True,
        is_hot=bool(data.get("is_hot", False)),
        test_status="ok",
        tested_at=now_shanghai(),
        **_public_contract_kwargs(data, contract_source),
        **_build_pricing_kwargs(data, data.get("category", "chat")),
    )
    db.add(pm)
    await db.flush()

    # 绑定渠道
    bound = 0
    for idx, ch_info in enumerate(channels):
        ch_id = ch_info.get("channel_id")
        priority = ch_info.get("priority", idx)

        # 验证渠道存在
        ch_result = await db.execute(select(Channel).where(Channel.id == ch_id))
        channel = ch_result.scalar_one_or_none()
        if not channel:
            continue
        channel_model = await _resolve_channel_model_binding(
            db,
            channel_id=ch_id,
            channel_model_id=ch_info.get("channel_model_id"),
        )
        _ensure_channel_model_ready_for_release(channel_model)
        upstream = channel_model.upstream_model if channel_model else ch_info.get("upstream_model", model_id)
        endpoint_type = (
            channel_model.endpoint_type
            if channel_model and channel_model.endpoint_type
            else _resolve_protocol(ch_info, upstream, data.get("category", "chat"))[0]
        )
        protocol_profile = (
            channel_model.protocol_profile
            if channel_model and channel_model.protocol_profile
            else _resolve_protocol(ch_info, upstream, data.get("category", "chat"))[1]
        )

        _ensure_binding_matches_public_contract(pm, channel_model)

        # 避免重复绑定（同渠道+同上游模型才算重复）
        mp_existing = await db.execute(
            select(ModelProvider).where(
                ModelProvider.published_model_id == pm.id,
                ModelProvider.channel_id == ch_id,
                ModelProvider.upstream_model == upstream,
            )
        )
        if mp_existing.scalar_one_or_none():
            continue

        db.add(ModelProvider(
            id=str(uuid.uuid4()),
            published_model_id=pm.id,
            channel_id=ch_id,
            upstream_model=upstream,
            channel_model_id=channel_model.id if channel_model else None,
            priority=priority,
            weight=_normalize_binding_weight(ch_info.get("weight")),
            is_active=True,
            endpoint_type=endpoint_type,
            protocol_profile=protocol_profile,
            test_payload=ch_info.get("test_payload"),
        ))
        bound += 1

    # 防止创建 0 绑定的孤儿模型
    if bound == 0:
        await db.delete(pm)
        await db.flush()
        raise HTTPException(status_code=400, detail="所有渠道绑定失败（渠道不存在或已绑定），模型未创建")

    await db.flush()
    invalidate_channel_cache()

    return {
        "model_id": model_id,
        "bound_channels": bound,
        "message": f"已发布模型 {model_id}，绑定 {bound} 个渠道",
    }


@router.post("/batch-publish")
async def batch_publish(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """从待发布池批量发布模型

    Body: { "model_names": ["gpt-4o", "claude-3"], "auto_bind": true }
    auto_bind: 自动从渠道库存绑定所有提供该模型的渠道
    """
    from app.models.channel import Channel, ChannelModel
    from app.core.pricing_sync import get_default_pricing

    model_names = data.get("model_names", [])
    auto_bind = data.get("auto_bind", True)
    if not model_names:
        raise HTTPException(status_code=400, detail="model_names 不能为空")

    created = 0
    skipped = 0
    bound = 0

    for name in model_names:
        # 检查是否已存在
        existing = await db.execute(
            select(PublishedModel).where(PublishedModel.model_id == name)
        )
        if existing.scalar_one_or_none():
            continue

        # 获取渠道库存中的定价信息
        cm_result = await db.execute(
            select(ChannelModel).where(ChannelModel.model_name == name, ChannelModel.is_active == True)
        )
        cms = cm_result.scalars().all()

        # 发布前检测：找到第一个可用的渠道
        check_passed = False
        if cms:
            for cm in cms:
                ch_result = await db.execute(select(Channel).where(Channel.id == cm.channel_id, Channel.is_active == True))
                ch = ch_result.scalar_one_or_none()
                if not ch:
                    continue
                result = await _pre_publish_check(ch, cm.upstream_model, cm.endpoint_type, cm.protocol_profile)
                if result["ok"]:
                    check_passed = True
                    break
        if not check_passed:
            skipped += 1
            continue

        # 推断分类
        cat = _detect_model_category(name)

        # 定价：取渠道库存最高价，或默认定价
        inp = max((cm.input_price for cm in cms), default=0)
        out = max((cm.output_price for cm in cms), default=0)
        per_req = max((cm.price_per_request for cm in cms), default=0)
        if inp == 0 and out == 0 and per_req == 0:
            pricing = get_default_pricing(name)
            if pricing:
                inp, out = pricing

        pricing_kwargs = _build_pricing_kwargs({
            "input_price": inp,
            "output_price": out,
            "price_per_request": per_req,
            "cost_input": inp,
            "cost_output": out,
            "cost_per_request": per_req,
            "sale_input": inp,
            "sale_output": out,
            "sale_per_request": per_req,
            "pricing_mode": "request" if per_req > 0 else "token",
        }, cat)

        pm = PublishedModel(
            id=str(uuid.uuid4()),
            model_id=name,
            display_name=name,
            category=cat,
            is_published=True,
            test_status="ok",
            tested_at=now_shanghai(),
            **_public_contract_kwargs({}, cms[0] if cms else None),
            **pricing_kwargs,
        )
        db.add(pm)
        await db.flush()
        created += 1

        # 自动绑定所有提供该模型的渠道
        if auto_bind and cms:
            for cm in cms:
                _ensure_binding_matches_public_contract(pm, cm)
                # 检查是否已绑定
                mp_existing = await db.execute(
                    select(ModelProvider).where(
                        ModelProvider.published_model_id == pm.id,
                        ModelProvider.channel_id == cm.channel_id,
                    )
                )
                if not mp_existing.scalar_one_or_none():
                    db.add(ModelProvider(
                        id=str(uuid.uuid4()),
                        published_model_id=pm.id,
                    channel_id=cm.channel_id,
                    upstream_model=cm.upstream_model,
                    channel_model_id=cm.id,
                    priority=0,
                        is_active=True,
                        endpoint_type=normalize_endpoint_type(cm.endpoint_type, cm.upstream_model, cat),
                        protocol_profile=cm.protocol_profile or infer_protocol_profile(cm.upstream_model, cat, cm.endpoint_type),
                        test_payload=cm.test_payload,
                    ))
                    bound += 1

    await db.flush()
    invalidate_channel_cache()

    return {
        "published": created,
        "bound": bound,
        "skipped": skipped,
        "message": f"已发布 {created} 个模型，绑定 {bound} 个渠道" + (f"，{skipped} 个检测失败跳过" if skipped else ""),
    }


@router.post("/publish-one")
async def publish_one(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """发布单个渠道模型

    两种模式:
    - 新建: { "action": "create", "upstream_model": "xxx", "channel_id": "xxx", "model_id": "my-custom-name", "input_price": 1.0, ... }
    - 绑定: { "action": "bind", "upstream_model": "xxx", "channel_id": "xxx", "target_model_id": "existing-model-id" }
    """
    action = data.get("action", "create")
    upstream_model = data.get("upstream_model")
    channel_id = data.get("channel_id")

    if not upstream_model or not channel_id:
        raise HTTPException(status_code=400, detail="upstream_model 和 channel_id 必填")

    if action == "bind":
        # 绑定到已有发布模型
        target = data.get("target_model_id")
        if not target:
            raise HTTPException(status_code=400, detail="target_model_id 必填")

        pm_result = await db.execute(
            select(PublishedModel).where(PublishedModel.model_id == target)
        )
        pm = pm_result.scalar_one_or_none()
        if not pm:
            raise HTTPException(status_code=404, detail=f"发布模型 {target} 不存在")

        # 检查是否已绑定
        existing = await db.execute(
            select(ModelProvider).where(
                ModelProvider.published_model_id == pm.id,
                ModelProvider.channel_id == channel_id,
                ModelProvider.upstream_model == upstream_model,
            )
        )
        if existing.scalar_one_or_none():
            return {"message": "已存在该绑定", "model_id": target}

        endpoint_type, protocol_profile = _resolve_protocol(data, upstream_model, pm.category)
        db.add(ModelProvider(
            id=str(uuid.uuid4()),
            published_model_id=pm.id,
            channel_id=channel_id,
            upstream_model=upstream_model,
            priority=0,
            is_active=True,
            endpoint_type=endpoint_type,
            protocol_profile=protocol_profile,
            test_payload=data.get("test_payload"),
        ))
        await db.flush()
        invalidate_channel_cache()
        return {"message": f"已绑定 {upstream_model} → {target}", "model_id": target}

    else:
        # 新建发布模型 — 先检测可用性
        ch_result = await db.execute(select(Channel).where(Channel.id == channel_id))
        ch = ch_result.scalar_one_or_none()
        if not ch:
            raise HTTPException(status_code=404, detail="渠道不存在")
        check = await _pre_publish_check(
            ch,
            upstream_model,
            data.get("endpoint_type"),
            data.get("protocol_profile"),
        )
        if not check["ok"]:
            raise HTTPException(status_code=400, detail=f"模型检测失败，无法发布: {check['error']}")

        model_id = data.get("model_id", upstream_model)

        existing = await db.execute(
            select(PublishedModel).where(PublishedModel.model_id == model_id)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail=f"模型 {model_id} 已存在，请使用绑定模式")

        from app.core.pricing_sync import get_default_pricing
        inp = data.get("input_price", 0)
        out = data.get("output_price", 0)
        per_req = data.get("price_per_request", 0)
        if inp == 0 and out == 0 and per_req == 0:
            pricing = get_default_pricing(upstream_model)
            if pricing:
                inp, out = pricing

        n = upstream_model.lower()
        if any(k in n for k in ("embedding", "embed")): cat = "embedding"
        elif any(k in n for k in ("dall-e", "imagen", "image")): cat = "image"
        elif any(k in n for k in ("tts", "whisper", "speech")): cat = "audio"
        else: cat = "chat"

        pm = PublishedModel(
            id=str(uuid.uuid4()),
            model_id=model_id,
            display_name=data.get("display_name", model_id),
            category=data.get("category", cat),
            is_published=True,
            is_hot=bool(data.get("is_hot", False)),
            test_status="ok",
            test_latency_ms=check.get("latency_ms"),
            tested_at=now_shanghai(),
            **_public_contract_kwargs(data),
            **_build_pricing_kwargs({
                **data,
                "input_price": inp,
                "output_price": out,
                "price_per_request": per_req,
            }, data.get("category", cat)),
        )
        db.add(pm)
        await db.flush()

        endpoint_type, protocol_profile = _resolve_protocol(data, upstream_model, data.get("category", cat))
        db.add(ModelProvider(
            id=str(uuid.uuid4()),
            published_model_id=pm.id,
            channel_id=channel_id,
            upstream_model=upstream_model,
            priority=0,
            is_active=True,
            endpoint_type=endpoint_type,
            protocol_profile=protocol_profile,
            test_payload=data.get("test_payload"),
        ))
        await db.flush()
        invalidate_channel_cache()
        return {"message": f"已创建并发布 {model_id}", "model_id": model_id}


@router.post("/recheck")
async def recheck_all_models_alias(
    safe_media: bool = Query(True, description="图片/视频默认只做安全探测；关闭后执行真实媒体探测"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """Alias — forwards to the real recheck implementation below"""
    return await _do_recheck(db, safe_media=safe_media)


@router.post("/{model_id:path}/example-assets/upload")
async def upload_published_model_example_asset(
    model_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """上传图像/视频模型示例素材，并追加到模型 example_assets。"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")
    if pm.category not in {"image", "video"}:
        raise HTTPException(status_code=400, detail="仅图像或视频模型支持示例素材")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")

    content_type = (file.content_type or "").lower()
    if pm.category == "image" and not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="图像模型仅支持上传图片文件")
    if pm.category == "video" and not content_type.startswith("video/"):
        raise HTTPException(status_code=400, detail="视频模型仅支持上传视频文件")

    ext = os.path.splitext(file.filename or "")[1]
    if not ext:
        ext = mimetypes.guess_extension(content_type) or (".mp4" if pm.category == "video" else ".png")
    safe_model_dir = pm.model_id.replace("/", "_")
    target_dir = os.path.join(EXAMPLE_ASSET_DIR, safe_model_dir)
    os.makedirs(target_dir, exist_ok=True)

    filename = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(target_dir, filename)
    with open(path, "wb") as f:
        f.write(content)

    public_url = f"/api/example-assets/{safe_model_dir}/{filename}"
    existing_assets = list(pm.example_assets or [])
    asset = {
        "type": pm.category,
        "url": public_url,
        "title": os.path.splitext(file.filename or filename)[0],
    }
    if pm.category == "video":
        existing_assets = [item for item in existing_assets if item.get("type") != "video"]
    existing_assets.append(asset)
    pm.example_assets = existing_assets
    await db.flush()
    invalidate_channel_cache()
    return {"message": "上传成功", "asset": asset, "example_assets": pm.example_assets}


@router.delete("/{model_id:path}/example-assets")
async def delete_published_model_example_asset(
    model_id: str,
    asset_url: str = Query(..., description="示例资源 URL"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """删除图像/视频模型示例素材，并在本地存储中移除对应文件。"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    existing_assets = list(pm.example_assets or [])
    next_assets = [item for item in existing_assets if str(item.get("url") or "") != asset_url]
    if len(next_assets) == len(existing_assets):
        raise HTTPException(status_code=404, detail="示例资源不存在")

    pm.example_assets = next_assets

    local_prefix = "/api/example-assets/"
    if asset_url.startswith(local_prefix):
        relative_path = asset_url[len(local_prefix):].lstrip("/")
        normalized_path = os.path.normpath(relative_path)
        if normalized_path.startswith("..") or normalized_path == ".":
            raise HTTPException(status_code=400, detail="示例资源路径非法")
        file_path = os.path.join(EXAMPLE_ASSET_DIR, normalized_path)
        if os.path.isfile(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass

    await db.flush()
    invalidate_channel_cache()
    return {"message": "删除成功", "example_assets": pm.example_assets}


# ── 渠道绑定管理：需要放在通配 model_id 路由之前，避免被 /{model_id:path} 抢先匹配 ──

@router.delete("/{model_id:path}/providers/{provider_id}")
async def remove_model_provider(
    model_id: str,
    provider_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """移除模型的一个渠道绑定"""
    result = await db.execute(
        select(ModelProvider)
        .join(PublishedModel)
        .where(
            ModelProvider.id == provider_id,
            PublishedModel.model_id == model_id,
        )
    )
    mp = result.scalar_one_or_none()
    if not mp:
        raise HTTPException(status_code=404, detail="绑定不存在")
    await db.delete(mp)
    await db.flush()
    invalidate_channel_cache()
    return {"message": "已移除"}


@router.put("/{model_id:path}/providers/order")
async def update_provider_order(
    model_id: str,
    data: list[dict],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新渠道路由配置

    Body: [{"provider_id": "xxx", "priority": 0, "weight": 30}, ...]
    priority 表示路由层，weight 表示同一层内的分流权重（null 继承渠道权重）。
    """
    pm_result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
        .options(selectinload(PublishedModel.providers))
    )
    pm = pm_result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    mp_map = {mp.id: mp for mp in pm.providers}
    updated = 0
    for item in data:
        pid = item.get("provider_id")
        mp = mp_map.get(pid)
        if mp is None:
            continue
        if "priority" in item:
            try:
                mp.priority = max(0, int(item.get("priority") or 0))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="路由优先级必须是大于等于 0 的整数")
        if "weight" in item:
            mp.weight = _normalize_binding_weight(item.get("weight"))
        updated += 1

    await db.flush()
    invalidate_channel_cache()
    return {"message": f"已更新 {updated} 个渠道的路由配置"}


@router.post("/{model_id:path}/example-assets/upload")
async def upload_published_model_example_asset(
    model_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """上传图像/视频模型示例素材，并追加到模型 example_assets。"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")
    if pm.category not in {"image", "video"}:
        raise HTTPException(status_code=400, detail="仅图像或视频模型支持示例素材")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")

    content_type = (file.content_type or "").lower()
    if pm.category == "image" and not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="图像模型仅支持上传图片文件")
    if pm.category == "video" and not content_type.startswith("video/"):
        raise HTTPException(status_code=400, detail="视频模型仅支持上传视频文件")

    ext = os.path.splitext(file.filename or "")[1]
    if not ext:
        ext = mimetypes.guess_extension(content_type) or (".mp4" if pm.category == "video" else ".png")
    safe_model_dir = pm.model_id.replace("/", "_")
    target_dir = os.path.join(EXAMPLE_ASSET_DIR, safe_model_dir)
    os.makedirs(target_dir, exist_ok=True)

    filename = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(target_dir, filename)
    with open(path, "wb") as f:
        f.write(content)

    public_url = f"/api/example-assets/{safe_model_dir}/{filename}"
    existing_assets = list(pm.example_assets or [])
    asset = {
        "type": pm.category,
        "url": public_url,
        "title": os.path.splitext(file.filename or filename)[0],
    }
    if pm.category == "video":
        existing_assets = [item for item in existing_assets if item.get("type") != "video"]
    existing_assets.append(asset)
    pm.example_assets = existing_assets
    await db.flush()
    invalidate_channel_cache()
    return {"message": "上传成功", "asset": asset, "example_assets": pm.example_assets}


@router.delete("/{model_id:path}/example-assets")
async def delete_published_model_example_asset(
    model_id: str,
    asset_url: str = Query(..., description="示例资源 URL"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """删除图像/视频模型示例素材，并在本地存储中移除对应文件。"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    existing_assets = list(pm.example_assets or [])
    next_assets = [item for item in existing_assets if str(item.get("url") or "") != asset_url]
    if len(next_assets) == len(existing_assets):
        raise HTTPException(status_code=404, detail="示例资源不存在")

    pm.example_assets = next_assets

    local_prefix = "/api/example-assets/"
    if asset_url.startswith(local_prefix):
        relative_path = asset_url[len(local_prefix):].lstrip("/")
        normalized_path = os.path.normpath(relative_path)
        if normalized_path.startswith("..") or normalized_path == ".":
            raise HTTPException(status_code=400, detail="示例资源路径非法")
        file_path = os.path.join(EXAMPLE_ASSET_DIR, normalized_path)
        if os.path.isfile(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass

    await db.flush()
    invalidate_channel_cache()
    return {"message": "删除成功", "example_assets": pm.example_assets}


# ── 渠道绑定管理：需要放在通配 model_id 路由之前，避免被 /{model_id:path} 抢先匹配 ──

@router.delete("/{model_id:path}/providers/{provider_id}")
async def remove_model_provider(
    model_id: str,
    provider_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """移除模型的一个渠道绑定"""
    result = await db.execute(
        select(ModelProvider)
        .join(PublishedModel)
        .where(
            ModelProvider.id == provider_id,
            PublishedModel.model_id == model_id,
        )
    )
    mp = result.scalar_one_or_none()
    if not mp:
        raise HTTPException(status_code=404, detail="绑定不存在")
    await db.delete(mp)
    await db.flush()
    invalidate_channel_cache()
    return {"message": "已移除"}


@router.put("/{model_id:path}/providers/order")
async def update_provider_order(
    model_id: str,
    data: list[dict],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新渠道路由配置

    Body: [{"provider_id": "xxx", "priority": 0, "weight": 30}, ...]
    priority 表示路由层，weight 表示同一层内的分流权重（null 继承渠道权重）。
    """
    pm_result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
        .options(selectinload(PublishedModel.providers))
    )
    pm = pm_result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    mp_map = {mp.id: mp for mp in pm.providers}
    updated = 0
    for item in data:
        pid = item.get("provider_id")
        mp = mp_map.get(pid)
        if mp is None:
            continue
        if "priority" in item:
            try:
                mp.priority = max(0, int(item.get("priority") or 0))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="路由优先级必须是大于等于 0 的整数")
        if "weight" in item:
            mp.weight = _normalize_binding_weight(item.get("weight"))
        updated += 1

    await db.flush()
    invalidate_channel_cache()
    return {"message": f"已更新 {updated} 个渠道的路由配置"}


@router.put("/{model_id:path}")
async def update_published_model(
    model_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新模型信息（定价、描述、上下架等）"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    allowed_fields = {
        "display_name", "description", "example_prompt", "example_assets", "category", "tags",
        "input_price", "output_price", "price_per_request", "context_length", "is_published", "is_hot",
        "group_ratios", "price_cap_input", "price_cap_output", "price_cap_request",
        "cost_input", "cost_output", "cost_cache_creation", "cost_cache_read",
        "cost_per_request", "cost_per_second",
        "cap_input", "cap_output", "cap_cache_creation", "cap_cache_read",
        "cap_per_request", "cap_per_second",
        "sale_input", "sale_output", "sale_cache_creation", "sale_cache_read",
        "sale_per_request", "sale_per_second",
        "markup_ratio", "pricing_mode", "pricing_rules",
        "price_source_cost", "price_source_cap", "price_updated_at",
        "distribution_commission_cap_rate",
        "contract_profile", "contract_version", "contract_fixed_parameters", "contract_allowed_parameters",
    }
    limited_fields = {
        "limited_sale_enabled", "limited_sale_starts_at", "limited_sale_ends_at",
        "limited_sale_input", "limited_sale_output",
        "limited_sale_cache_creation", "limited_sale_cache_read",
        "limited_sale_per_request", "limited_sale_per_second",
    }
    for key, value in data.items():
        if key in allowed_fields:
            setattr(pm, key, value)

    if {"contract_profile", "contract_fixed_parameters", "contract_allowed_parameters"}.intersection(data):
        providers_result = await db.execute(
            select(ModelProvider)
            .where(ModelProvider.published_model_id == pm.id)
            .options(selectinload(ModelProvider.channel).selectinload(Channel.models))
        )
        incompatible = [
            provider for provider in providers_result.scalars().all()
            if not provider_matches_public_contract(pm, provider)
        ]
        if incompatible:
            raise HTTPException(
                status_code=422,
                detail="新的对外契约与现有渠道绑定不兼容；请先替换不匹配的渠道 SKU，再保存。",
            )

    if limited_fields.intersection(data.keys()) or ("pricing_mode" in data and pm.limited_sale_enabled):
        merged_limited = {
            "limited_sale_enabled": data.get("limited_sale_enabled", pm.limited_sale_enabled),
            "limited_sale_starts_at": data.get("limited_sale_starts_at", pm.limited_sale_starts_at),
            "limited_sale_ends_at": data.get("limited_sale_ends_at", pm.limited_sale_ends_at),
            "limited_sale_input": data.get("limited_sale_input", pm.limited_sale_input),
            "limited_sale_output": data.get("limited_sale_output", pm.limited_sale_output),
            "limited_sale_cache_creation": data.get("limited_sale_cache_creation", pm.limited_sale_cache_creation),
            "limited_sale_cache_read": data.get("limited_sale_cache_read", pm.limited_sale_cache_read),
            "limited_sale_per_request": data.get("limited_sale_per_request", pm.limited_sale_per_request),
            "limited_sale_per_second": data.get("limited_sale_per_second", pm.limited_sale_per_second),
        }
        for key, value in _limited_sale_kwargs(merged_limited, pm.pricing_mode or "token").items():
            setattr(pm, key, value)

    if "endpoint_type" in data:
        resolved_endpoint = normalize_endpoint_type(data.get("endpoint_type"), pm.model_id, pm.category)
        resolved_profile = data.get("protocol_profile") or infer_protocol_profile(pm.model_id, pm.category, resolved_endpoint)
        provider_result = await db.execute(
            select(ModelProvider).where(ModelProvider.published_model_id == pm.id)
        )
        for mp in provider_result.scalars().all():
            mp.endpoint_type = resolved_endpoint
            mp.protocol_profile = resolved_profile

    pricing_snapshot = {
        key: getattr(pm, key, 0.0)
        for key in (
            "cost_input", "cost_output", "cost_cache_creation", "cost_cache_read",
            "cost_per_request", "cost_per_second",
            "sale_input", "sale_output", "sale_cache_creation", "sale_cache_read",
            "sale_per_request", "sale_per_second",
        )
    }
    pricing_snapshot["pricing_mode"] = pm.pricing_mode or "token"
    max_commission_rate = _pricing_margin_cap_rate(pricing_snapshot)
    if pm.distribution_commission_cap_rate is not None:
        current_cap_rate = max(0.0, min(1.0, float(pm.distribution_commission_cap_rate or 0.0)))
        if current_cap_rate > max_commission_rate + 0.000001:
            raise HTTPException(
                status_code=400,
                detail=f"模型渠道分成上限不能高于当前模型毛利率 {max_commission_rate * 100:.2f}%",
            )
        pm.distribution_commission_cap_rate = round(current_cap_rate, 6)

    await db.flush()
    invalidate_channel_cache()
    return {"message": "更新成功"}


@router.delete("/{model_id:path}")
async def delete_published_model(
    model_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """删除模型（同时删除所有渠道绑定）"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    provider_ids_result = await db.execute(
        select(ModelProvider.id).where(ModelProvider.published_model_id == pm.id)
    )
    provider_ids = [row[0] for row in provider_ids_result.all()]

    if provider_ids:
        from app.models.channel_cost import ChannelCostLog
        await db.execute(
            update(ChannelCostLog)
            .where(ChannelCostLog.provider_id.in_(provider_ids))
            .values(provider_id=None)
        )

    from app.models.channel_cost import ChannelCostLog
    await db.execute(
        update(ChannelCostLog)
        .where(ChannelCostLog.published_model_id == pm.id)
        .values(published_model_id=None)
    )

    await db.delete(pm)
    await db.flush()
    invalidate_channel_cache()
    return {"message": "删除成功"}


@router.post("/{model_id:path}/toggle")
async def toggle_published(
    model_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """一键上架/下架"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")
    pm.is_published = not pm.is_published
    await db.flush()
    invalidate_channel_cache()
    return {"model_id": model_id, "is_published": pm.is_published}


# ── 渠道绑定管理 ──

@router.get("/{model_id:path}/providers")
async def list_model_providers(
    model_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取模型绑定的所有渠道"""
    result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
        .options(selectinload(PublishedModel.providers).selectinload(ModelProvider.channel))
    )
    pm = result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    return [_model_provider_binding_to_dict(mp) for mp in sorted(pm.providers, key=_provider_route_sort_key)]


@router.post("/{model_id:path}/providers")
async def add_model_provider(
    model_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """为模型绑定一个渠道"""
    channel_id = data.get("channel_id")
    if not channel_id:
        raise HTTPException(status_code=400, detail="缺少 channel_id")

    # 验证模型存在
    pm_result = await db.execute(
        select(PublishedModel).where(PublishedModel.model_id == model_id)
    )
    pm = pm_result.scalar_one_or_none()
    if not pm:
        raise HTTPException(status_code=404, detail="模型不存在")

    # 验证渠道存在
    ch_result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = ch_result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    channel_model = await _resolve_channel_model_binding(
        db,
        channel_id=channel_id,
        channel_model_id=data.get("channel_model_id"),
    )
    _ensure_channel_model_ready_for_release(channel_model)
    upstream_model = channel_model.upstream_model if channel_model else data.get("upstream_model", model_id)
    endpoint_type = (
        channel_model.endpoint_type
        if channel_model and channel_model.endpoint_type
        else normalize_endpoint_type(data.get("endpoint_type"), upstream_model, pm.category)
    )
    protocol_profile = (
        channel_model.protocol_profile
        if channel_model and channel_model.protocol_profile
        else data.get("protocol_profile") or infer_protocol_profile(upstream_model, pm.category, endpoint_type)
    )
    _ensure_binding_matches_public_contract(pm, channel_model)

    # 检查是否已绑定
    existing = await db.execute(
        select(ModelProvider).where(
            ModelProvider.published_model_id == pm.id,
            ModelProvider.channel_id == channel_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"渠道 {channel.name} 已绑定到模型 {model_id}")

    mp = ModelProvider(
        id=str(uuid.uuid4()),
        published_model_id=pm.id,
        channel_id=channel_id,
        upstream_model=upstream_model,
        channel_model_id=channel_model.id if channel_model else None,
        priority=data.get("priority", 0),
        weight=_normalize_binding_weight(data.get("weight")),
        is_active=True,
        endpoint_type=endpoint_type,
        protocol_profile=protocol_profile,
        test_payload=data.get("test_payload") if data.get("test_payload") is not None else (
            channel_model.test_payload if channel_model else None
        ),
    )
    db.add(mp)
    await db.flush()
    invalidate_channel_cache()

    return {
        "id": mp.id,
        "message": f"已将渠道 {channel.name} 绑定到模型 {model_id}",
    }


# ── 测试 ──

@router.post("/{model_id:path}/test")
async def test_model_providers(
    model_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """按优先级顺序逐个测试模型的所有渠道"""
    from app.providers import get_provider

    result = await db.execute(
        select(ModelProvider)
        .join(PublishedModel)
        .join(Channel, ModelProvider.channel_id == Channel.id)
        .where(
            PublishedModel.model_id == model_id,
            ModelProvider.is_active == True,
            Channel.is_active == True,
        )
        .options(
            selectinload(ModelProvider.channel).selectinload(Channel.models),
            selectinload(ModelProvider.published_model),
        )
        .order_by(ModelProvider.priority.asc(), Channel.priority.desc())
    )
    providers = result.scalars().all()

    if not providers:
        pm_result = await db.execute(
            select(PublishedModel).where(PublishedModel.model_id == model_id)
        )
        pm = pm_result.scalar_one_or_none()
        if not pm:
            raise HTTPException(status_code=404, detail=f"模型 {model_id} 不存在")
        now = now_shanghai()
        pm.test_status = "failed"
        pm.test_error = "无可用渠道"
        pm.test_latency_ms = None
        pm.tested_at = now
        invalidate_channel_cache()
        from app.core.alerts import send_model_all_down_alert
        asyncio.create_task(send_model_all_down_alert(model_id, pm.test_error))
        return {
            "model_id": model_id,
            "total": 0,
            "available": 0,
            "test_status": pm.test_status,
            "test_error": pm.test_error,
            "tested_at": pm.tested_at.isoformat() if pm.tested_at else None,
            "results": [],
        }

    dt = datetime
    from app.models.channel import ChannelModel

    import httpx

    # 根据模型名称推断类型
    category = providers[0].published_model.category or _guess_category(model_id)

    pm = providers[0].published_model
    results = []
    now = now_shanghai()
    for mp in providers:
        channel = mp.channel
        base_url = channel.base_url.rstrip("/")
        gemini_native_base = _normalize_gemini_native_base_url(base_url)
        timeout_seconds = _detect_timeout_seconds(mp.upstream_model, category)
        start = time.time()
        endpoint_type = mp.endpoint_type_resolved
        profile = mp.protocol_profile_resolved
        bound_cm = next(
            (model for model in (channel.__dict__.get("models") or []) if model.id == mp.channel_model_id),
            None,
        )
        if bound_cm is None:
            bound_cm = next(
                (
                    model for model in (channel.__dict__.get("models") or [])
                    if model.upstream_model == mp.upstream_model or model.model_name == mp.upstream_model
                ),
                None,
            )
        if bound_cm is not None:
            endpoint_type = normalize_endpoint_type(bound_cm.endpoint_type, bound_cm.upstream_model, category)
            profile = bound_cm.protocol_profile or profile
        try:
            if is_vidu_media_profile(profile):
                check = await _pre_publish_check(channel, mp.upstream_model, endpoint_type, profile)
                if not check["ok"]:
                    raise RuntimeError(check["error"] or "Vidu 凭证检测失败")
                latency = int((time.time() - start) * 1000)
                results.append({
                    "priority": mp.priority, "channel_name": channel.name,
                    "upstream_model": mp.upstream_model, "status": "ok", "latency_ms": latency,
                    "note": check.get("note"),
                })
                if bound_cm:
                    bound_cm.test_status = "ok"; bound_cm.test_latency_ms = latency; bound_cm.test_error = None; bound_cm.tested_at = now
                continue
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                headers = bearer_auth_headers(channel.api_key)
                gemini_native_headers = api_key_headers("x-goog-api-key", channel.api_key)
                if category == "embedding":
                    resp = await client.post(f"{base_url}/embeddings", headers=headers,
                        json={"model": mp.upstream_model, "input": "hello"})
                    resp.raise_for_status()
                elif category == "image":
                    await _run_channel_model_probe(
                        client,
                        channel,
                        mp.upstream_model,
                        category,
                        endpoint_type,
                        mp.test_payload or (bound_cm.test_payload if bound_cm else None),
                        profile,
                    )
                elif category == "tts":
                    resp = await client.post(f"{base_url}/audio/speech", headers=headers,
                        json={"model": mp.upstream_model, "input": "hello", "voice": "alloy"})
                    if resp.status_code >= 400:
                        raise Exception(f"HTTP {resp.status_code}")
                elif category == "video":
                    await _run_channel_model_probe(
                        client,
                        channel,
                        mp.upstream_model,
                        category,
                        endpoint_type,
                        {"body": _build_video_test_payload(mp.upstream_model, profile)},
                        profile,
                    )
                elif category == "transcribe":
                    # 语音转文字仍依赖文件上传，跳过自动检测
                    raise Exception(f"{category} 模型无法自动检测，跳过")
                elif category == "rerank":
                    resp = await client.post(f"{base_url}/rerank", headers=headers,
                        json={"model": mp.upstream_model, "query": "hello", "documents": ["hi", "world"]})
                    resp.raise_for_status()
                else:
                    provider = get_provider(channel, mp)
                    await provider.chat_completions({
                        "model": mp.upstream_model,
                        "messages": [{"role": "user", "content": "hi"}],
                        # 思考模型需要为思考预留 token，否则探活必然返回空正文
                        "max_tokens": 512,
                    })

            latency = int((time.time() - start) * 1000)
            results.append({
                "priority": mp.priority, "channel_name": channel.name,
                "upstream_model": mp.upstream_model, "status": "ok", "latency_ms": latency,
            })
            if channel.status != "active" or channel.consecutive_failures:
                channel.status = "active"
                channel.consecutive_failures = 0
                channel.auto_disabled_at = None
                invalidate_channel_cache()
            cm = bound_cm
            if cm is None:
                cm_result = await db.execute(
                    select(ChannelModel)
                    .where(ChannelModel.channel_id == mp.channel_id, ChannelModel.upstream_model == mp.upstream_model)
                    .limit(1)
                )
                cm = cm_result.scalar_one_or_none()
            if cm:
                cm.test_status = "ok"; cm.test_latency_ms = latency; cm.test_error = None; cm.tested_at = now
        except Exception as e:
            latency = int((time.time() - start) * 1000)
            err_msg = _describe_test_exception(e)
            results.append({
                "priority": mp.priority, "channel_name": channel.name,
                "upstream_model": mp.upstream_model, "status": "error", "latency_ms": latency, "error": err_msg,
            })
            cm = bound_cm
            if cm is None:
                cm_result = await db.execute(
                    select(ChannelModel)
                    .where(ChannelModel.channel_id == mp.channel_id, ChannelModel.upstream_model == mp.upstream_model)
                    .limit(1)
                )
                cm = cm_result.scalar_one_or_none()
            if cm:
                cm.test_status = "error"; cm.test_latency_ms = latency; cm.test_error = err_msg; cm.tested_at = now

    ok_count = sum(1 for r in results if r["status"] == "ok")
    if category == "transcribe":
        pm.test_status = "untested"
        pm.test_error = f"{category} 模型无法自动检测，跳过"
        pm.test_latency_ms = None
    elif ok_count > 0:
        pm.test_status = "ok"
        pm.test_error = None
        pm.test_latency_ms = min(
            (r["latency_ms"] for r in results if r["status"] == "ok" and r.get("latency_ms") is not None),
            default=None,
        )
    else:
        pm.test_status = "failed"
        first_error = next((r.get("error") for r in results if r["status"] != "ok" and r.get("error")), None)
        pm.test_error = first_error or "全部渠道检测失败"
        pm.test_latency_ms = None
        from app.core.alerts import send_model_all_down_alert
        asyncio.create_task(send_model_all_down_alert(model_id, pm.test_error))
    pm.tested_at = now

    return {
        "model_id": model_id,
        "total": len(results),
        "available": ok_count,
        "test_status": pm.test_status,
        "test_error": pm.test_error,
        "tested_at": pm.tested_at.isoformat() if pm.tested_at else None,
        "results": results,
    }


# ── 批量可用性检测 ──

async def _do_recheck(db: AsyncSession, safe_media: bool = True):
    """重新检测所有模型的可用性，更新检测状态"""
    import asyncio
    import httpx
    from app.providers import get_provider
    from app.core.alerts import send_model_all_down_alert

    result = await db.execute(
        select(PublishedModel)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
            .selectinload(Channel.models)
        )
    )
    all_models = result.scalars().all()

    if not all_models:
        return {"message": "没有模型", "total": 0}

    sem = asyncio.Semaphore(10)
    now = now_shanghai()
    ok_count = 0
    fail_count = 0
    skipped_count = 0
    results = []

    async def check_one(pm: PublishedModel):
        nonlocal ok_count, fail_count, skipped_count
        try:
            providers = sorted(
                (
                    mp for mp in pm.providers
                    if mp.is_active and loaded_channel(mp) and loaded_channel(mp).is_active
                ),
                key=_provider_route_sort_key,
            )
            if not providers:
                pm.test_status = "failed"
                pm.test_error = "无可用渠道"
                pm.tested_at = now
                pm.test_latency_ms = None
                fail_count += 1
                results.append({"model_id": pm.model_id, "status": "failed", "error": "无可用渠道"})
                asyncio.create_task(send_model_all_down_alert(pm.model_id, pm.test_error))
                return

            # 优先用 category 字段，没有则按模型名推断
            category = pm.category or _guess_category(pm.model_id.lower())
        except Exception as e:
            pm.test_status = "failed"
            pm.test_error = f"检测初始化失败: {str(e)[:150]}"
            pm.tested_at = now
            fail_count += 1
            results.append({"model_id": pm.model_id, "status": "failed", "error": pm.test_error})
            return

        async with sem:
            provider_results = []
            for provider in providers:
                channel = provider.channel
                base_url = channel.base_url.rstrip("/")
                profile = provider.protocol_profile_resolved
                endpoint_type = provider.endpoint_type_resolved
                bound_cm = next(
                    (model for model in (channel.__dict__.get("models") or []) if model.id == provider.channel_model_id),
                    None,
                )
                if bound_cm is None:
                    bound_cm = next(
                        (
                            model for model in (channel.__dict__.get("models") or [])
                            if model.upstream_model == provider.upstream_model
                            or model.model_name == provider.upstream_model
                        ),
                        None,
                    )
                if bound_cm is not None:
                    endpoint_type = normalize_endpoint_type(bound_cm.endpoint_type, bound_cm.upstream_model, category)
                    profile = bound_cm.protocol_profile or profile

                start = time.time()
                timeout_seconds = _detect_timeout_seconds(provider.upstream_model, category)
                try:
                    safe_native_media_probe = (
                        is_vidu_media_profile(profile)
                        or _is_kling_native_image_channel(channel, endpoint_type, profile)
                    )
                    if safe_media and category in {"image", "video"} and not safe_native_media_probe:
                        provider_results.append({
                            "priority": provider.priority,
                            "channel_name": channel.name,
                            "upstream_model": provider.upstream_model,
                            "status": "skipped",
                            "latency_ms": None,
                            "error": "媒体模型已跳过真实探测",
                        })
                        continue

                    if is_vidu_media_profile(profile):
                        check = await _pre_publish_check(
                            channel,
                            provider.upstream_model,
                            endpoint_type,
                            profile,
                        )
                        latency = int((time.time() - start) * 1000)
                        if not check["ok"]:
                            raise RuntimeError(check["error"] or "Vidu 凭证检测失败")
                        provider_results.append({
                            "priority": provider.priority,
                            "channel_name": channel.name,
                            "upstream_model": provider.upstream_model,
                            "status": "ok",
                            "latency_ms": latency,
                            "note": check.get("note"),
                        })
                        if bound_cm:
                            bound_cm.test_status = "ok"; bound_cm.test_latency_ms = latency; bound_cm.test_error = None; bound_cm.tested_at = now
                        continue

                    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                        if category == "embedding":
                            resp = await client.post(
                                f"{base_url}/embeddings",
                                headers=bearer_auth_headers(channel.api_key),
                                json={"model": provider.upstream_model, "input": "hello"},
                            )
                            resp.raise_for_status()
                        elif category == "tts":
                            resp = await client.post(
                                f"{base_url}/audio/speech",
                                headers=bearer_auth_headers(channel.api_key),
                                json={"model": provider.upstream_model, "input": "hello", "voice": "alloy"},
                            )
                            resp.raise_for_status()
                        elif category == "video":
                            await _run_channel_model_probe(
                                client,
                                channel,
                                provider.upstream_model,
                                category,
                                endpoint_type,
                                {"body": _build_video_test_payload(provider.upstream_model, profile)},
                                profile,
                            )
                        elif category == "transcribe":
                            raise Exception(f"{category} 模型无法自动检测，跳过")
                        elif category == "rerank":
                            resp = await client.post(
                                f"{base_url}/rerank",
                                headers=bearer_auth_headers(channel.api_key),
                                json={"model": provider.upstream_model, "query": "hello", "documents": ["hi", "world"]},
                            )
                            resp.raise_for_status()
                        elif category == "image":
                            await _run_channel_model_probe(
                                client,
                                channel,
                                provider.upstream_model,
                                category,
                                endpoint_type,
                                provider.test_payload or (bound_cm.test_payload if bound_cm else None),
                                profile,
                            )
                        else:
                            upstream_provider = get_provider(channel, provider)
                            await upstream_provider.chat_completions({
                                "model": provider.upstream_model,
                                "messages": [{"role": "user", "content": "hi"}],
                                # 思考模型需要为思考预留 token，否则探活必然返回空正文
                                "max_tokens": 512,
                            })

                        latency = int((time.time() - start) * 1000)
                    provider_results.append({
                        "priority": provider.priority,
                        "channel_name": channel.name,
                        "upstream_model": provider.upstream_model,
                        "status": "ok",
                        "latency_ms": latency,
                    })
                    if channel.status != "active" or channel.consecutive_failures:
                        channel.status = "active"
                        channel.consecutive_failures = 0
                        channel.auto_disabled_at = None
                        invalidate_channel_cache()
                    if bound_cm:
                        bound_cm.test_status = "ok"; bound_cm.test_latency_ms = latency; bound_cm.test_error = None; bound_cm.tested_at = now
                except Exception as e:
                    latency = int((time.time() - start) * 1000)
                    err_msg = _describe_test_exception(e)
                    provider_results.append({
                        "priority": provider.priority,
                        "channel_name": channel.name,
                        "upstream_model": provider.upstream_model,
                        "status": "error",
                        "latency_ms": latency,
                        "error": err_msg,
                    })
                    if bound_cm:
                        bound_cm.test_status = "error"; bound_cm.test_latency_ms = latency; bound_cm.test_error = err_msg; bound_cm.tested_at = now

            ok_provider_results = [r for r in provider_results if r["status"] == "ok"]
            skipped_provider_results = [r for r in provider_results if r["status"] == "skipped"]
            if category == "transcribe":
                pm.test_status = "untested"
                pm.test_error = f"{category} 模型无法自动检测，跳过"
                pm.test_latency_ms = None
                skipped_count += 1
                results.append({
                    "model_id": pm.model_id,
                    "status": "untested",
                    "error": pm.test_error,
                    "providers": provider_results,
                })
            elif ok_provider_results:
                pm.test_status = "ok"
                pm.test_error = None
                pm.test_latency_ms = min(
                    (r["latency_ms"] for r in ok_provider_results if r.get("latency_ms") is not None),
                    default=None,
                )
                ok_count += 1
                results.append({
                    "model_id": pm.model_id,
                    "status": "ok",
                    "latency_ms": pm.test_latency_ms,
                    "available": len(ok_provider_results),
                    "total_providers": len(provider_results),
                    "providers": provider_results,
                })
            elif skipped_provider_results:
                pm.test_status = "untested"
                pm.test_error = "媒体模型已跳过真实探测"
                pm.test_latency_ms = None
                skipped_count += 1
                results.append({
                    "model_id": pm.model_id,
                    "status": "untested",
                    "error": pm.test_error,
                    "available": 0,
                    "skipped": len(skipped_provider_results),
                    "total_providers": len(provider_results),
                    "providers": provider_results,
                })
            else:
                pm.test_status = "failed"
                first_error = next((r.get("error") for r in provider_results if r.get("error")), None)
                pm.test_error = first_error or "全部渠道检测失败"
                pm.test_latency_ms = None
                fail_count += 1
                asyncio.create_task(send_model_all_down_alert(pm.model_id, pm.test_error))
                results.append({
                    "model_id": pm.model_id,
                    "status": "failed",
                    "error": pm.test_error,
                    "available": 0,
                    "total_providers": len(provider_results),
                    "providers": provider_results,
                })
            pm.tested_at = now

    tasks = [check_one(pm) for pm in all_models]
    await asyncio.gather(*tasks, return_exceptions=True)
    await db.commit()

    return {
        "total": len(all_models),
        "ok": ok_count,
        "failed": fail_count,
        "skipped": skipped_count,
        "safe_media": safe_media,
        "results": sorted(results, key=lambda x: (0 if x["status"] == "ok" else 1, x["model_id"])),
    }


# ── 辅助函数 ──

def _provider_channel_cost_reference(mp: ModelProvider) -> dict:
    """生成已发布模型中的只读渠道成本参考。

    渠道模型是成本的唯一录入位置；这里仅返回给后台定价页面展示，
    绝不把渠道成本覆盖为发布模型的统一用户售价。
    """
    channel = loaded_channel(mp)
    if channel is None:
        return {
            "id": mp.id,
            "channel_id": mp.channel_id,
            "channel_name": f"已删除渠道 {mp.channel_id}",
            "channel_provider": "",
            "channel_status": "missing",
            "channel_is_active": False,
            "channel_priority": 0,
            "channel_weight": 0,
            "channel_model_id": mp.channel_model_id,
            "channel_sku": None,
            "upstream_model": mp.upstream_model,
            "priority": mp.priority,
            "weight": mp.weight,
            "effective_weight": _binding_weight_value(mp, None),
            "is_active": False,
            "endpoint_type": mp.endpoint_type,
            "protocol_profile": mp.protocol_profile,
            "pricing_mode": "token",
            "input_price": 0.0,
            "output_price": 0.0,
            "cache_creation_price": 0.0,
            "cache_read_price": 0.0,
            "price_per_request": 0.0,
            "price_per_second": 0.0,
            "price_source": None,
            "fixed_parameters": None,
            "allowed_parameters": None,
            "cost_confirmed": False,
        }

    models = loaded_channel_models(channel)
    channel_model = next((model for model in models if model.id == mp.channel_model_id), None)
    if channel_model is None:
        channel_model = next(
            (
                model for model in models
                if model.upstream_model == mp.upstream_model
                or model.model_name == mp.upstream_model
            ),
            None,
        )

    # ``price_source`` 是渠道模型成本确认的唯一来源。历史数据偶尔会带有
    # 大小写或空白，接口层统一归一化，避免渠道侧已人工确认、发布页却显示
    # “待确认”的错误状态。
    price_source = str(channel_model.price_source or "").strip().lower() if channel_model else ""

    return {
        "id": mp.id,
        "channel_id": mp.channel_id,
        "channel_name": channel.name,
        "channel_provider": channel.provider,
        "channel_status": channel.status,
        "channel_is_active": channel.is_active,
        "channel_priority": channel.priority,
        "channel_weight": channel.weight,
        "channel_model_id": mp.channel_model_id,
        "channel_sku": channel_model.model_name if channel_model else None,
        "upstream_model": mp.upstream_model,
        "priority": mp.priority,
        "weight": mp.weight,
        "effective_weight": _binding_weight_value(mp, channel),
        "is_active": mp.is_active,
        "endpoint_type": mp.endpoint_type_resolved,
        "protocol_profile": mp.protocol_profile_resolved,
        "pricing_mode": (channel_model.pricing_mode if channel_model else "token") or "token",
        "input_price": finite_float(channel_model.input_price) if channel_model else 0.0,
        "output_price": finite_float(channel_model.output_price) if channel_model else 0.0,
        "cache_creation_price": finite_float(channel_model.cache_creation_price) if channel_model else 0.0,
        "cache_read_price": finite_float(channel_model.cache_read_price) if channel_model else 0.0,
        "price_per_request": finite_float(channel_model.price_per_request) if channel_model else 0.0,
        "price_per_second": finite_float(channel_model.price_per_second) if channel_model else 0.0,
        "price_source": price_source or None,
        "fixed_parameters": channel_model.fixed_parameters if channel_model else None,
        "allowed_parameters": channel_model.allowed_parameters if channel_model else None,
        "cost_confirmed": price_source == "manual",
    }


def _model_provider_binding_to_dict(mp: ModelProvider) -> dict:
    channel = loaded_channel(mp)
    return {
        "id": mp.id,
        "channel_id": mp.channel_id,
        "channel_name": channel.name if channel else f"已删除渠道 {mp.channel_id}",
        "channel_provider": channel.provider if channel else "",
        "channel_status": channel.status if channel else "missing",
        "channel_priority": channel.priority if channel else 0,
        "channel_weight": channel.weight if channel else 0,
        "channel_model_id": mp.channel_model_id,
        "upstream_model": mp.upstream_model,
        "endpoint_type": mp.endpoint_type_resolved if channel else mp.endpoint_type,
        "protocol_profile": mp.protocol_profile_resolved if channel else mp.protocol_profile,
        "test_payload": mp.test_payload,
        "priority": mp.priority,
        "weight": mp.weight,
        "effective_weight": _binding_weight_value(mp, channel),
        "is_active": bool(mp.is_active and channel),
    }


def _model_to_dict(pm: PublishedModel) -> dict:
    sorted_providers = sorted(
        pm.providers,
        key=_provider_route_sort_key,
    )
    active_providers = [mp for mp in sorted_providers if mp.is_active and loaded_channel(mp)]
    active_channels = [
        mp for mp in active_providers
        if provider_has_usable_channel(mp)
    ]
    primary_provider = active_providers[0] if active_providers else None
    provider_channels = [
        _provider_channel_cost_reference(mp)
        for mp in sorted_providers
    ]
    provider_channel_names = []
    seen_channel_names = set()
    for item in provider_channels:
        channel_name = item["channel_name"]
        if channel_name not in seen_channel_names:
            provider_channel_names.append(channel_name)
            seen_channel_names.add(channel_name)

    # 优先使用 PublishedModel 自身的检测结果（recheck 写入），回退到 ChannelModel 聚合
    test_status = pm.test_status or "untested"
    test_latency_ms = pm.test_latency_ms
    test_error = pm.test_error
    tested_at = pm.tested_at

    # 如果 PublishedModel 自身没有检测结果，从 ChannelModel 聚合
    if test_status == "untested":
        for mp in active_providers:
            channel = loaded_channel(mp)
            cm = next((m for m in loaded_channel_models(channel) if m.upstream_model == mp.upstream_model), None)
            if not cm or not cm.test_status:
                continue
            if cm.test_status == "ok":
                test_status = "ok"
                if test_latency_ms is None or (cm.test_latency_ms and cm.test_latency_ms < test_latency_ms):
                    test_latency_ms = cm.test_latency_ms
                if tested_at is None or (cm.tested_at and cm.tested_at > tested_at):
                    tested_at = cm.tested_at
                test_error = None
            elif test_status != "ok":
                test_status = "failed"
                test_error = cm.test_error
                test_latency_ms = cm.test_latency_ms
                if tested_at is None or (cm.tested_at and cm.tested_at > tested_at):
                    tested_at = cm.tested_at

    # 阶段一：保留旧字段，同时返回三层价格结构
    markup = pm.markup_ratio or 1.3
    charge_input = pm.effective_sale_input
    charge_output = pm.effective_sale_output
    charge_cache_creation = pm.effective_sale_cache_creation
    charge_cache_read = pm.effective_sale_cache_read
    charge_per_request = pm.effective_sale_per_request
    charge_per_second = pm.effective_sale_per_second
    limited_sale_status = pm.limited_sale_status()

    payload = {
        "id": pm.id,
        "model_id": pm.model_id,
        "display_name": pm.display_name,
        "description": pm.description,
        "example_prompt": pm.example_prompt,
        "example_assets": pm.example_assets or [],
        "category": pm.category,
        "contract_profile": contract_profile_for_model(pm, primary_provider),
        "contract_version": pm.contract_version or "v1",
        "contract_fixed_parameters": pm.contract_fixed_parameters,
        "contract_allowed_parameters": pm.contract_allowed_parameters,
        "input_price": pm.input_price,
        "output_price": pm.output_price,
        "price_per_request": pm.price_per_request,
        "cost_input": pm.cost_input,
        "cost_output": pm.cost_output,
        "cost_cache_creation": pm.cost_cache_creation,
        "cost_cache_read": pm.cost_cache_read,
        "cost_per_request": pm.cost_per_request,
        "cost_per_second": pm.cost_per_second,
        "cap_input": pm.cap_input,
        "cap_output": pm.cap_output,
        "cap_cache_creation": pm.cap_cache_creation,
        "cap_cache_read": pm.cap_cache_read,
        "cap_per_request": pm.cap_per_request,
        "cap_per_second": pm.cap_per_second,
        "sale_input": pm.sale_input,
        "sale_output": pm.sale_output,
        "sale_cache_creation": pm.sale_cache_creation,
        "sale_cache_read": pm.sale_cache_read,
        "sale_per_request": pm.sale_per_request,
        "sale_per_second": pm.sale_per_second,
        "limited_sale_enabled": pm.limited_sale_enabled,
        "limited_sale_starts_at": pm.limited_sale_starts_at.isoformat() if pm.limited_sale_starts_at else None,
        "limited_sale_ends_at": pm.limited_sale_ends_at.isoformat() if pm.limited_sale_ends_at else None,
        "limited_sale_input": pm.limited_sale_input,
        "limited_sale_output": pm.limited_sale_output,
        "limited_sale_cache_creation": pm.limited_sale_cache_creation,
        "limited_sale_cache_read": pm.limited_sale_cache_read,
        "limited_sale_per_request": pm.limited_sale_per_request,
        "limited_sale_per_second": pm.limited_sale_per_second,
        "limited_sale_status": limited_sale_status,
        "limited_sale_active": limited_sale_status == "active",
        "effective_sale_input": round(charge_input, 4),
        "effective_sale_output": round(charge_output, 4),
        "effective_sale_cache_creation": round(charge_cache_creation, 4),
        "effective_sale_cache_read": round(charge_cache_read, 4),
        "effective_sale_per_request": round(charge_per_request, 4),
        "effective_sale_per_second": round(charge_per_second, 4),
        "charge_input": round(charge_input, 4),
        "charge_output": round(charge_output, 4),
        "charge_per_request": round(charge_per_request, 4),
        "charge_per_second": round(charge_per_second, 4),
        "markup_rate": markup,
        "markup_ratio": pm.markup_ratio,
        "pricing_mode": pm.pricing_mode,
        "pricing_rules": pm.pricing_rules,
        "price_source_cost": pm.price_source_cost,
        "price_source_cap": pm.price_source_cap,
        "price_updated_at": pm.price_updated_at.isoformat() if pm.price_updated_at else None,
        "distribution_commission_cap_rate": None if pm.distribution_commission_cap_rate is None else float(pm.distribution_commission_cap_rate or 0.0),
        "distribution_margin_cap_rate": round(_pricing_margin_cap_rate({
            "pricing_mode": pm.pricing_mode,
            "cost_input": pm.cost_input,
            "cost_output": pm.cost_output,
            "cost_cache_creation": pm.cost_cache_creation,
            "cost_cache_read": pm.cost_cache_read,
            "cost_per_request": pm.cost_per_request,
            "cost_per_second": pm.cost_per_second,
            "sale_input": pm.sale_input,
            "sale_output": pm.sale_output,
            "sale_cache_creation": pm.sale_cache_creation,
            "sale_cache_read": pm.sale_cache_read,
            "sale_per_request": pm.sale_per_request,
            "sale_per_second": pm.sale_per_second,
        }), 6),
        "price_cap_input": pm.price_cap_input,
        "price_cap_output": pm.price_cap_output,
        "price_cap_request": pm.price_cap_request,
        "context_length": pm.context_length,
        "is_published": pm.is_published,
        "is_hot": bool(pm.is_hot),
        "tags": pm.tags or [],
        "group_ratios": pm.group_ratios,
        "test_status": test_status,
        "test_error": test_error,
        "test_latency_ms": test_latency_ms,
        "tested_at": tested_at.isoformat() if tested_at else None,
        "provider_count": len(active_providers),
        "available_count": len(active_channels),
        "providers": [loaded_channel(mp).provider for mp in active_providers if loaded_channel(mp)],
        "provider_channels": provider_channels,
        "provider_channel_names": provider_channel_names,
        "endpoint_type": primary_provider.endpoint_type_resolved if primary_provider else infer_endpoint_type(pm.model_id, pm.category),
        "protocol_profile": contract_profile_for_model(pm, primary_provider),
        "created_at": pm.created_at.isoformat() if pm.created_at else None,
    }
    return json_safe_value(payload)
