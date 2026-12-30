import asyncio
import csv
import io
import json
import math
import time
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import now_shanghai
from app.database import get_db
from app.core.auth import require_super_admin, get_current_user
from app.models.user import User
from app.models.channel import Channel, ChannelModel
from app.models.channel_cost import ChannelCostLog
from app.schemas.schemas import ChannelCreate, ChannelUpdate, ChannelResponse
from app.core.model_protocols import (
    infer_endpoint_type,
    infer_protocol_profile,
    is_kling_image_profile,
    is_vidu_media_profile,
    normalize_endpoint_type,
    validate_protocol_profile_endpoint,
)
from app.core.channel_sku_profiles import validate_sku_profile_configuration
from app.core.router import ChannelRouter
from app.core.model_provider_utils import loaded_channel, provider_has_usable_channel
from app.core.json_safety import finite_float, json_safe_value
from app.core.channel_balance import (
    BALANCE_MONITORING_API_SYNC,
    normalize_channel_balance_configuration,
    refresh_channel_balance,
)
from app.core.channel_balance_sync import (
    query_upstream_balance,
    refresh_official_balance,
    supports_balance_api_sync,
)
from app.core.upstream_headers import bearer_auth_headers

router = APIRouter(prefix="/channels", tags=["渠道管理"])

CHANNEL_PRICING_MODES = {"token", "request", "second"}


def _as_optional_str(value: object | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_str(value: object | None, default: str = "") -> str:
    text = _as_optional_str(value)
    return text if text is not None else default


def _as_optional_float(value: object | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _as_float(value: object | None, default: float = 0.0) -> float:
    number = _as_optional_float(value)
    return default if number is None else number


def _as_int(value: object | None, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _as_bool(value: object | None, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in {"", "0", "false", "no", "off"}
    return bool(value)


def _as_datetime(value: object | None, default: datetime | None = None) -> datetime | None:
    return value if isinstance(value, datetime) else default


def _as_dict(value: object | None) -> dict | None:
    return value if isinstance(value, dict) else None


def _as_list(value: object | None) -> list | None:
    return value if isinstance(value, list) else None


def _sanitize_balance_breakdown(value: object | None) -> dict[str, float] | None:
    if not isinstance(value, dict):
        return None
    breakdown: dict[str, float] = {}
    for key, raw_value in value.items():
        if isinstance(raw_value, bool):
            continue
        number = _as_optional_float(raw_value)
        if number is not None:
            breakdown[str(key)] = number
    return breakdown or None


def _balance_response_snapshot(channel: Channel) -> SimpleNamespace:
    fields = (
        "base_url",
        "extra_config",
        "balance_account_type",
        "balance_monitoring_mode",
        "balance_unit",
        "balance_sync_interval_seconds",
        "balance_last_sync_attempt_at",
        "balance_sync_error",
        "balance_breakdown",
        "balance",
        "reported_balance",
        "reported_balance_currency",
        "reported_balance_updated_at",
        "reported_balance_source",
        "estimated_balance",
        "estimated_balance_updated_at",
        "balance_freshness_status",
        "balance_status",
        "low_balance_threshold",
        "critical_balance_threshold",
        "balance_check_enabled",
        "auto_disable_on_exhausted",
        "is_active",
    )
    snapshot = SimpleNamespace(**{field: getattr(channel, field, None) for field in fields})
    refresh_channel_balance(snapshot)
    _prepare_channel_balance_response(snapshot)
    return snapshot


def _serialize_channel_model_response(model: ChannelModel) -> dict:
    upstream_model = _as_str(getattr(model, "upstream_model", None) or getattr(model, "model_name", None))
    model_name = _as_str(getattr(model, "model_name", None) or upstream_model)
    price_per_request = _as_float(getattr(model, "price_per_request", 0.0))
    price_per_second = _as_float(getattr(model, "price_per_second", 0.0))
    pricing_mode = _normalize_channel_pricing_mode(
        _as_optional_str(getattr(model, "pricing_mode", None)),
        price_per_request=price_per_request,
        price_per_second=price_per_second,
    )
    return {
        "id": _as_str(getattr(model, "id", None)),
        "channel_id": _as_str(getattr(model, "channel_id", None)),
        "model_name": model_name,
        "upstream_model": upstream_model,
        "public_model_key": _as_optional_str(getattr(model, "public_model_key", None)),
        "input_price": _as_float(getattr(model, "input_price", 0.0)),
        "output_price": _as_float(getattr(model, "output_price", 0.0)),
        "cache_creation_price": _as_float(getattr(model, "cache_creation_price", 0.0)),
        "cache_read_price": _as_float(getattr(model, "cache_read_price", 0.0)),
        "pricing_mode": pricing_mode,
        "price_per_request": price_per_request,
        "price_per_second": price_per_second,
        "fallback_priority": _as_int(getattr(model, "fallback_priority", 0), 0),
        "is_active": _as_bool(getattr(model, "is_active", None), True),
        "price_source": _as_optional_str(getattr(model, "price_source", None)),
        "endpoint_type": _as_optional_str(getattr(model, "endpoint_type", None)),
        "protocol_profile": _as_optional_str(getattr(model, "protocol_profile", None)),
        "test_payload": _as_dict(getattr(model, "test_payload", None)),
        "fixed_parameters": _as_dict(getattr(model, "fixed_parameters", None)),
        "allowed_parameters": _as_dict(getattr(model, "allowed_parameters", None)),
        "availability_tracking": _as_bool(getattr(model, "availability_tracking", None), False),
        "availability_status": _as_str(getattr(model, "availability_status", None), "manual"),
        "last_seen_at": _as_datetime(getattr(model, "last_seen_at", None)),
        "missing_since": _as_datetime(getattr(model, "missing_since", None)),
        "missing_sync_count": _as_int(getattr(model, "missing_sync_count", 0), 0),
        "availability_reason": _as_optional_str(getattr(model, "availability_reason", None)),
    }


def _serialize_channel_response(
    channel: Channel,
    *,
    today_cost: object | None = 0.0,
    seven_day_cost: object | None = 0.0,
) -> dict:
    balance = _balance_response_snapshot(channel)
    models = getattr(channel, "models", None) or []
    return {
        "id": _as_str(getattr(channel, "id", None)),
        "name": _as_str(getattr(channel, "name", None)),
        "provider": _as_str(getattr(channel, "provider", None), "custom"),
        "base_url": _as_str(getattr(channel, "base_url", None)),
        "priority": _as_int(getattr(channel, "priority", 0), 0),
        "weight": _as_int(getattr(channel, "weight", 1), 1),
        "is_active": _as_bool(getattr(channel, "is_active", None), True),
        "status": _as_str(getattr(channel, "status", None), "active"),
        "consecutive_failures": _as_int(getattr(channel, "consecutive_failures", 0), 0),
        "max_failures": _as_int(getattr(channel, "max_failures", 3), 3),
        "rate_limit": _as_int(getattr(channel, "rate_limit", 0), 0),
        "daily_limit": _as_int(getattr(channel, "daily_limit", 0), 0),
        "balance": _as_optional_float(getattr(balance, "balance", None)),
        "balance_account_type": _as_str(getattr(balance, "balance_account_type", None), "third_party"),
        "balance_monitoring_mode": _as_str(getattr(balance, "balance_monitoring_mode", None), "disabled"),
        "balance_unit": _as_optional_str(getattr(balance, "balance_unit", None)),
        "balance_sync_interval_seconds": _as_int(getattr(balance, "balance_sync_interval_seconds", 1800), 1800),
        "balance_last_sync_attempt_at": _as_datetime(getattr(balance, "balance_last_sync_attempt_at", None)),
        "balance_sync_error": _as_optional_str(getattr(balance, "balance_sync_error", None)),
        "balance_breakdown": _sanitize_balance_breakdown(getattr(balance, "balance_breakdown", None)),
        "balance_api_sync_supported": _as_bool(getattr(balance, "balance_api_sync_supported", None), False),
        "dmx_balance_credentials_configured": _as_bool(
            getattr(balance, "dmx_balance_credentials_configured", None),
            False,
        ),
        "reported_balance": _as_optional_float(getattr(balance, "reported_balance", None)),
        "reported_balance_currency": _as_optional_str(getattr(balance, "reported_balance_currency", None)),
        "reported_balance_updated_at": _as_datetime(getattr(balance, "reported_balance_updated_at", None)),
        "reported_balance_source": _as_optional_str(getattr(balance, "reported_balance_source", None)),
        "estimated_balance": _as_optional_float(getattr(balance, "estimated_balance", None)),
        "estimated_balance_updated_at": _as_datetime(getattr(balance, "estimated_balance_updated_at", None)),
        "balance_freshness_status": _as_optional_str(getattr(balance, "balance_freshness_status", None)),
        "balance_status": _as_optional_str(getattr(balance, "balance_status", None)),
        "low_balance_threshold": _as_optional_float(getattr(balance, "low_balance_threshold", None)),
        "critical_balance_threshold": _as_optional_float(getattr(balance, "critical_balance_threshold", None)),
        "balance_check_enabled": _as_bool(getattr(balance, "balance_check_enabled", None), False),
        "auto_disable_on_exhausted": _as_bool(getattr(balance, "auto_disable_on_exhausted", None), False),
        "today_cost": round(_as_float(today_cost, 0.0), 6),
        "seven_day_cost": round(_as_float(seven_day_cost, 0.0), 6),
        "description": _as_optional_str(getattr(channel, "description", None)),
        "group": _as_optional_str(getattr(channel, "group", None)),
        "tags": _as_list(getattr(channel, "tags", None)),
        "max_concurrency": _as_int(getattr(channel, "max_concurrency", 0), 0),
        "timeout_seconds": _as_int(getattr(channel, "timeout_seconds", 30), 30),
        "error_rate_threshold": _as_float(getattr(channel, "error_rate_threshold", 0.5), 0.5),
        "cooldown_seconds": _as_int(getattr(channel, "cooldown_seconds", 300), 300),
        "model_catalog_enabled": _as_bool(getattr(channel, "model_catalog_enabled", None), True),
        "auto_sync_enabled": _as_bool(getattr(channel, "auto_sync_enabled", None), False),
        "sync_interval_seconds": _as_int(getattr(channel, "sync_interval_seconds", 3600), 3600),
        "last_synced_at": _as_datetime(getattr(channel, "last_synced_at", None)),
        "sync_status": _as_optional_str(getattr(channel, "sync_status", None)),
        "sync_remove_stale": _as_bool(getattr(channel, "sync_remove_stale", None), False),
        "pricing_sync_enabled": _as_bool(getattr(channel, "pricing_sync_enabled", None), False),
        "last_pricing_synced_at": _as_datetime(getattr(channel, "last_pricing_synced_at", None)),
        "pricing_sync_status": _as_optional_str(getattr(channel, "pricing_sync_status", None)),
        "created_at": _as_datetime(getattr(channel, "created_at", None), now_shanghai()),
        "models": [_serialize_channel_model_response(model) for model in models],
    }


def _normalize_sku_parameters(
    fixed_parameters: dict | None,
    allowed_parameters: dict | None,
) -> tuple[dict | None, dict | None]:
    """仅保存结构化 SKU 参数配置，避免管理端写入不可执行的任意规则。"""
    fixed = dict(fixed_parameters or {})
    allowed = dict(allowed_parameters or {})
    if not all(isinstance(key, str) and key.strip() for key in fixed):
        raise HTTPException(status_code=422, detail="固定参数名称必须是非空字符串")
    if not all(isinstance(key, str) and key.strip() for key in allowed):
        raise HTTPException(status_code=422, detail="可选参数名称必须是非空字符串")
    overlap = set(fixed).intersection(allowed)
    if overlap:
        raise HTTPException(status_code=422, detail=f"参数不能同时固定和开放：{', '.join(sorted(overlap))}")
    for name, rule in allowed.items():
        if not isinstance(rule, dict):
            raise HTTPException(status_code=422, detail=f"参数 {name} 的约束必须是对象")
        if "min" in rule and "max" in rule:
            try:
                if float(rule["min"]) > float(rule["max"]):
                    raise HTTPException(status_code=422, detail=f"参数 {name} 的最小值不能大于最大值")
            except (TypeError, ValueError):
                raise HTTPException(status_code=422, detail=f"参数 {name} 的范围必须是数字")
    return fixed or None, allowed or None


def _normalize_public_model_key(value: object | None) -> str | None:
    """将智能发现的可选发布建议规范为可存储值。

    该字段只是管理端的分组提示，不能替代 ChannelModel 的 SKU、上游模型名
    或 PublishedModel 的实际绑定关系。
    """
    key = str(value or "").strip()
    if not key:
        return None
    if len(key) > 100:
        raise HTTPException(status_code=422, detail="建议发布模型名不能超过 100 个字符")
    return key


def _normalize_sku_name(value: object | None) -> str:
    name = str(value or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="渠道 SKU 名称不能为空")
    if len(name) > 100:
        raise HTTPException(status_code=422, detail="渠道 SKU 名称不能超过 100 个字符")
    return name


def _normalize_channel_name(value: object | None) -> str:
    name = str(value or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="供应商名称不能为空")
    if len(name) > 100:
        raise HTTPException(status_code=422, detail="供应商名称不能超过 100 个字符")
    return name


def _normalize_channel_base_url(value: object | None) -> str:
    base_url = str(value or "").strip().rstrip("/")
    if not base_url:
        raise HTTPException(status_code=422, detail="API 地址不能为空")
    if len(base_url) > 500:
        raise HTTPException(status_code=422, detail="API 地址不能超过 500 个字符")
    return base_url


def _channel_identity_key(name: object | None, base_url: object | None) -> tuple[str, str]:
    return (
        _normalize_channel_name(name).casefold(),
        _normalize_channel_base_url(base_url).casefold(),
    )


async def _ensure_unique_channel_identity(
    db: AsyncSession,
    name: object | None,
    base_url: object | None,
    *,
    exclude_channel_id: str | None = None,
) -> None:
    """Prevent duplicate supplier rows for the same displayed channel endpoint."""
    name_key, base_url_key = _channel_identity_key(name, base_url)
    query = select(Channel.id).where(
        func.lower(func.trim(Channel.name)) == name_key,
        func.lower(func.rtrim(func.trim(Channel.base_url), "/")) == base_url_key,
    )
    if exclude_channel_id:
        query = query.where(Channel.id != exclude_channel_id)
    if (await db.execute(query.limit(1))).first():
        raise HTTPException(status_code=409, detail="已存在相同名称和 API 地址的供应商")


async def _ensure_unique_channel_sku_name(
    db: AsyncSession,
    channel_id: str,
    model_name: str,
    *,
    exclude_model_id: str | None = None,
) -> None:
    """同一渠道内 SKU 名保持唯一；不同渠道可以使用同名规格。"""
    query = select(ChannelModel.id).where(
        ChannelModel.channel_id == channel_id,
        func.lower(ChannelModel.model_name) == model_name.casefold(),
    )
    if exclude_model_id:
        query = query.where(ChannelModel.id != exclude_model_id)
    if (await db.execute(query)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"当前供应商已存在渠道 SKU：{model_name}")


def _prepare_channel_balance_response(channel: Channel) -> Channel:
    """补充前端所需的余额同步能力标记，并标准化兼容字段。

    DMX 的系统令牌不能返回给浏览器。这里仅返回“凭证是否已保存”的状态，
    让编辑页能够把留空理解为保持不变，而不是要求管理员重复录入。
    """
    normalize_channel_balance_configuration(channel)
    channel.balance_api_sync_supported = supports_balance_api_sync(channel)
    base_url = str(getattr(channel, "base_url", "") or "").lower()
    extra_config = getattr(channel, "extra_config", None) or {}
    channel.dmx_balance_credentials_configured = bool(
        ("dmxapi.cn" in base_url or "dmxapi.com" in base_url)
        and (extra_config.get("dmx_system_token") or extra_config.get("system_token"))
        and (extra_config.get("dmx_user_id") or extra_config.get("rix_api_user") or extra_config.get("user_id"))
    )
    return channel


def _merge_channel_extra_config(channel: Channel, incoming_extra_config: dict | None) -> dict | None:
    """DMX 编辑只允许补充/覆盖凭证，避免敏感字段因普通保存被清空。"""
    base_url = str(getattr(channel, "base_url", "") or "").lower()
    is_dmx_channel = "dmxapi.cn" in base_url or "dmxapi.com" in base_url
    if not is_dmx_channel:
        return incoming_extra_config

    merged_extra_config = dict(getattr(channel, "extra_config", None) or {})
    if incoming_extra_config:
        merged_extra_config.update(incoming_extra_config)
    return merged_extra_config or None


def _normalize_channel_pricing_mode(
    value: str | None,
    *,
    price_per_request: float = 0.0,
    price_per_second: float = 0.0,
) -> str:
    """将渠道模型成本单位限定为当前后台支持的三种稳定口径。"""
    requested = str(value or "").strip()
    if requested in CHANNEL_PRICING_MODES:
        return requested
    if float(price_per_second or 0) > 0:
        return "second"
    if float(price_per_request or 0) > 0:
        return "request"
    return "token"


def _manual_channel_price_source(data: dict, fallback: str | None = None) -> str | None:
    """只要管理员录入任一种成本，就标记为人工确认。"""
    if any(float(data.get(key, 0) or 0) > 0 for key in (
        "input_price", "output_price", "cache_creation_price", "cache_read_price",
        "price_per_request", "price_per_second",
    )):
        return "manual"
    return fallback


def _guess_channel_model_category(model: ChannelModel) -> str:
    endpoint_type = (getattr(model, "endpoint_type", None) or "").strip()
    if endpoint_type == "embeddings":
        return "embedding"
    if endpoint_type == "images_generations":
        return "image"
    if endpoint_type == "audio_speech":
        return "tts"
    if endpoint_type == "audio_transcriptions":
        return "transcribe"
    if endpoint_type == "rerank":
        return "rerank"

    name = f"{model.model_name} {model.upstream_model}".lower()
    if any(k in name for k in ("embedding", "embed", "bge-", "gte-")):
        return "embedding"
    if any(k in name for k in (
        "image2video", "text2video", "sora", "video", "kling", "vidu", "runway",
        "luma", "pika", "cogvideo", "hailuo", "seedance", "t2v", "i2v", "r2v",
    )):
        return "video"
    if any(k in name for k in (
        "dall-e", "imagen", "image", "flux", "cogview", "stable-diffusion", "sd-",
        "t2i", "i2i", "text2image", "image2image",
    )):
        return "image"
    if "wan" in name:
        if any(k in name for k in ("t2i", "i2i", "image")):
            return "image"
        if any(k in name for k in ("t2v", "i2v", "r2v", "video", "-get", "_get")):
            return "video"
    if any(k in name for k in ("tts", "speech")):
        return "tts"
    if any(k in name for k in ("transcribe", "whisper", "stt")):
        return "transcribe"
    if any(k in name for k in ("reranker", "rerank")):
        return "rerank"
    return "chat"


def _select_channel_test_model(channel: Channel) -> ChannelModel:
    models = [m for m in channel.models if m.is_active] or list(channel.models)
    return next((m for m in models if _guess_channel_model_category(m) == "chat"), models[0])


def _channel_probe_timeout(channel: Channel, category: str) -> httpx.Timeout:
    configured = float(getattr(channel, "timeout_seconds", 0) or 30)
    if category == "image":
        configured = max(configured, 90.0)
    elif category == "video":
        configured = max(configured, 60.0)
    return httpx.Timeout(configured, connect=10.0)


def _image_probe_size(model_name: str) -> str:
    name = (model_name or "").lower()
    if "wan" in name and any(k in name for k in ("t2i", "i2i", "image")):
        return "1280*1280"
    return "1024x1024"


def _uses_minimal_image_payload(model_name: str) -> bool:
    return (model_name or "").lower().startswith("gpt-image-2")


def _is_kling_native_image_channel(
    channel: Channel,
    endpoint_type: str | None,
    protocol_profile: str | None = None,
) -> bool:
    """Kling 原厂图片走平台异步入口，但上游探测仍需使用原厂图片路径。"""
    provider = str(getattr(channel, "provider", "") or "").strip().lower()
    return provider == "kling" and (
        endpoint_type in {"responses", "images_generations"}
        or is_kling_image_profile(protocol_profile)
    )


def _channel_model_category_hint(channel: Channel, endpoint_type: str | None) -> str | None:
    """用渠道适配器补足协议推断上下文。

    Kling 原厂适配器当前只承接图片生成，管理端保存时如果没有显式传
    protocol_profile，也应落到 kling_text2image，而不是通用 responses_media。
    """
    provider = str(getattr(channel, "provider", "") or "").strip().lower()
    endpoint = str(endpoint_type or "").strip()
    if provider == "kling" and endpoint in {"responses", "images_generations"}:
        return "image"
    return None


def _normalize_channel_model_endpoint_and_profile(
    channel: Channel,
    upstream_model: str | None,
    endpoint_type: str | None,
    protocol_profile: str | None,
) -> tuple[str, str]:
    endpoint = normalize_endpoint_type(endpoint_type, upstream_model or "", None)
    category_hint = _channel_model_category_hint(channel, endpoint)
    if category_hint and not endpoint_type:
        endpoint = normalize_endpoint_type(endpoint_type, upstream_model or "", category_hint)
    profile = protocol_profile or infer_protocol_profile(upstream_model or "", category_hint, endpoint)
    return endpoint, profile


def _kling_probe_auth_error(response: httpx.Response) -> str | None:
    """安全探测仍要明确拦截鉴权错误，不能把它误当成参数校验成功。"""
    if response.status_code in {401, 403}:
        return "HTTP 鉴权被拒绝"
    try:
        payload = response.json()
        detail = json.dumps(payload, ensure_ascii=False).lower()
    except Exception:
        detail = (response.text or "").lower()
    auth_markers = ("unauthor", "authentication", "api key", "apikey", "access key", "token", "鉴权", "认证", "密钥")
    return "上游返回鉴权错误" if any(marker in detail for marker in auth_markers) else None


async def _probe_kling_native_image_channel(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    headers: dict[str, str],
    upstream_model: str,
) -> None:
    """用必定无效的请求校验可灵路径与鉴权，绝不创建收费图片任务。"""
    response = await client.post(
        f"{base_url}/v1/images/generations",
        headers=headers,
        # prompt 是必填字段，n=0 同样无效；两者一起确保不会创建任务或消耗额度。
        json={"model_name": upstream_model, "n": 0},
    )
    auth_error = _kling_probe_auth_error(response)
    if auth_error:
        raise ValueError(f"可灵渠道{auth_error}")
    if response.status_code >= 500:
        response.raise_for_status()
    if response.status_code in {400, 422}:
        # 参数校验错误证明已命中原厂路径，且鉴权未被上游拒绝。
        return
    if response.status_code >= 400:
        response.raise_for_status()

    # 安全测试不应收到成功的任务创建响应；宁可提示管理员人工确认，也不能误触发计费任务。
    raise RuntimeError("可灵安全测试收到异常成功响应，未将其标记为可用；请检查上游请求规则")


def _format_probe_error(exc: Exception) -> str:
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
        message = f"HTTP {resp.status_code} {resp.reason_phrase}".strip()
        if detail:
            message = f"{message}: {detail}"
        return message[:300]
    return (str(exc).strip() or exc.__class__.__name__)[:300]


async def _probe_channel_model(channel: Channel, model: ChannelModel, *, stream_chat: bool = False) -> tuple[str, int]:
    category = _guess_channel_model_category(model)
    endpoint_type = normalize_endpoint_type(model.endpoint_type, model.upstream_model, category)
    base_url = channel.base_url.rstrip("/")
    upstream_model = model.upstream_model or model.model_name
    headers = bearer_auth_headers(channel.api_key)

    # 原生 Vidu 媒体提交即创建付费任务。渠道检测只校验同一 Token 能否访问
    # 官方积分接口，绝不为探活生成视频或图片。
    if is_vidu_media_profile(model.protocol_profile):
        balance = await query_upstream_balance(channel)
        if balance.get("status") != "ok":
            raise RuntimeError(str(balance.get("message") or "Vidu 凭证检测失败"))
        return category, 0

    async with httpx.AsyncClient(timeout=_channel_probe_timeout(channel, category)) as client:
        if category == "embedding" or endpoint_type == "embeddings":
            resp = await client.post(
                f"{base_url}/embeddings",
                headers=headers,
                json={"model": upstream_model, "input": "hello"},
            )
            resp.raise_for_status()
            return category, 0

        if category == "image" or endpoint_type == "images_generations":
            if _is_kling_native_image_channel(channel, endpoint_type, model.protocol_profile):
                await _probe_kling_native_image_channel(
                    client,
                    base_url=base_url,
                    headers=headers,
                    upstream_model=upstream_model,
                )
                return category, 0
            if endpoint_type == "responses":
                resp = await client.post(
                    f"{base_url}/responses",
                    headers=headers,
                    json={
                        "model": upstream_model,
                        "input": {
                            "messages": [
                                {
                                    "role": "user",
                                    "content": [{"text": "a cute cat sitting on a chair"}],
                                }
                            ]
                        },
                        "parameters": {"n": 1, "size": _image_probe_size(upstream_model)},
                    },
                )
            else:
                image_body = {
                    "model": upstream_model,
                    "prompt": "一只坐在窗边看雨的橘猫",
                }
                if not _uses_minimal_image_payload(upstream_model):
                    image_body.update({
                        "n": 1,
                        "size": _image_probe_size(upstream_model),
                    })
                resp = await client.post(
                    f"{base_url}/images/generations",
                    headers=headers,
                    json=image_body,
                )
            resp.raise_for_status()
            return category, 0

        if category == "tts" or endpoint_type == "audio_speech":
            resp = await client.post(
                f"{base_url}/audio/speech",
                headers=headers,
                json={"model": upstream_model, "input": "hello", "voice": "alloy"},
            )
            resp.raise_for_status()
            return category, 0

        if category == "rerank" or endpoint_type == "rerank":
            resp = await client.post(
                f"{base_url}/rerank",
                headers=headers,
                json={"model": upstream_model, "query": "hello", "documents": ["hi", "world"]},
            )
            resp.raise_for_status()
            return category, 0

        if category in {"transcribe", "video"}:
            return category, 0

        body = {
            "model": upstream_model,
            "messages": [{"role": "user", "content": "hi"}],
            # 思考模型 5 个 token 会被思考耗尽，正文为空，渠道测试永远失败
            "max_tokens": 512,
        }
        if stream_chat:
            body["stream"] = True
            first_chunk_at = 0
            started = time.time()
            async with client.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers=headers,
                json=body,
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if line.startswith("data: ") and not first_chunk_at:
                        first_chunk_at = int((time.time() - started) * 1000)
                    if line.strip() == "data: [DONE]":
                        break
            return category, first_chunk_at

        resp = await client.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json=body,
        )
        resp.raise_for_status()
        return category, 0


def _iso_shanghai(value: datetime | None) -> str | None:
    if not value:
        return None
    if value.tzinfo is not None:
        return value.astimezone(ZoneInfo("Asia/Shanghai")).isoformat()
    return value.replace(tzinfo=ZoneInfo("Asia/Shanghai")).isoformat()

# CSV 列头（中英文对照）
TEMPLATE_HEADERS = [
    "渠道名称", "供应商", "API地址", "API密钥",
    "优先级", "权重", "渠道SKU名称", "上游模型名", "建议发布模型名",
    "输入价格(¥/1M)", "输出价格(¥/1M)",
    "缓存创建价格(¥/1M)", "缓存命中价格(¥/1M)",
]

VALID_PROVIDERS = {
    "openai", "anthropic", "gemini", "deepseek", "zhipu",
    "qwen", "moonshot", "azure", "ollama", "vllm", "custom",
    "siliconflow",
}


@router.get("/template")
async def download_template(_: User = Depends(require_super_admin)):
    """下载批量导入 CSV 模板"""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(TEMPLATE_HEADERS)
    # 示例行 1：同一渠道两个模型
    writer.writerow([
        "OpenAI官方", "openai", "https://api.openai.com/v1", "sk-your-key-here",
        "0", "1", "gpt-4o", "gpt-4o", "5.0", "15.0",
    ])
    writer.writerow([
        "OpenAI官方", "openai", "https://api.openai.com/v1", "sk-your-key-here",
        "0", "1", "gpt-4o-mini", "gpt-4o-mini", "0.15", "0.6",
    ])
    # 示例行 2：另一个渠道
    writer.writerow([
        "DeepSeek", "deepseek", "https://api.deepseek.com/v1", "sk-your-deepseek-key",
        "1", "1", "deepseek-chat", "deepseek-chat", "0.14", "0.28",
    ])
    writer.writerow([
        "YXT渠道", "openai", "https://ymcas-llm.yxt.com/ymcas-ai/multi-model/v1/", "your-api-key",
        "0", "1", "gpt-4.1", "gpt-4.1", "2.0", "8.0",
    ])
    output.seek(0)
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="channel_template.csv"'},
    )


@router.post("/bulk-import")
async def bulk_import_channels(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """批量导入渠道（CSV 文件）

    规则：
    - 同渠道名 + 同 base_url 的行合并为一个渠道
    - 渠道名已存在则跳过该渠道（不覆盖）
    - 每行代表该渠道下的一个模型
    - 返回详细的导入报告
    """
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="仅支持 .csv 文件")

    content = await file.read()
    # 自动检测编码（支持 UTF-8 BOM 和 GBK）
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb2312"):
        try:
            text = content.decode(enc)
            break
        except Exception:
            continue
    else:
        raise HTTPException(status_code=400, detail="文件编码不支持，请使用 UTF-8 或 GBK")

    reader = csv.DictReader(io.StringIO(text))

    # 验证列头
    if reader.fieldnames is None:
        raise HTTPException(status_code=400, detail="CSV 文件为空或格式错误")

    # 支持中文列头和英文别名
    header_map = {
        "渠道名称": "name", "供应商": "provider", "API地址": "base_url", "API密钥": "api_key",
        "优先级": "priority", "权重": "weight",
        "对外模型名": "model_name", "渠道SKU名称": "model_name", "上游模型名": "upstream_model",
        "建议发布模型名": "public_model_key",
        "输入价格(¥/1M)": "input_price", "输出价格(¥/1M)": "output_price",
        "缓存创建价格(¥/1M)": "cache_creation_price", "缓存命中价格(¥/1M)": "cache_read_price",
        # 英文别名
        "name": "name", "provider": "provider", "base_url": "base_url", "api_key": "api_key",
        "priority": "priority", "weight": "weight",
        "model_name": "model_name", "upstream_model": "upstream_model", "public_model_key": "public_model_key",
        "input_price": "input_price", "output_price": "output_price",
        "cache_creation_price": "cache_creation_price", "cache_read_price": "cache_read_price",
    }

    required = {"name", "provider", "base_url", "api_key", "model_name", "upstream_model"}
    found_fields = {header_map.get(f.strip()) for f in (reader.fieldnames or [])}
    missing = required - found_fields
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"CSV 缺少必要列: {missing}。请使用下载的模板文件。",
        )

    # 解析所有行，按 (渠道名, base_url) 分组
    channels_map: dict[tuple, dict] = {}
    row_errors: list[dict] = []
    row_num = 1  # 防止空 CSV 时 row_num 未定义

    for row_num, raw_row in enumerate(reader, start=2):
        row = {header_map.get(k.strip(), k.strip()): v.strip() for k, v in raw_row.items() if k}

        # 基础验证
        errors = []
        name = row.get("name", "").strip()
        provider = row.get("provider", "").strip().lower()
        base_url = row.get("base_url", "").strip()
        api_key_val = row.get("api_key", "").strip()
        model_name = row.get("model_name", "").strip()
        upstream_model = row.get("upstream_model", "").strip()
        public_model_key = row.get("public_model_key", "").strip()

        try:
            name = _normalize_channel_name(name)
        except HTTPException as exc:
            errors.append(str(exc.detail))
        try:
            base_url = _normalize_channel_base_url(base_url)
        except HTTPException as exc:
            errors.append(str(exc.detail))
        if provider not in VALID_PROVIDERS:
            errors.append(f"供应商 '{provider}' 无效，可选: {', '.join(sorted(VALID_PROVIDERS))}")
        if not base_url or not base_url.startswith("http"):
            errors.append("API地址格式不正确")
        if not api_key_val:
            errors.append("API密钥不能为空")
        if not model_name:
            errors.append("渠道 SKU 名称不能为空")
        if not upstream_model:
            errors.append("上游模型名不能为空")
        if len(public_model_key) > 100:
            errors.append("建议发布模型名不能超过 100 个字符")

        try:
            input_price = float(row.get("input_price", "0") or "0")
            output_price = float(row.get("output_price", "0") or "0")
            cache_creation_price = float(row.get("cache_creation_price", "0") or "0")
            cache_read_price = float(row.get("cache_read_price", "0") or "0")
            priority = int(row.get("priority", "0") or "0")
            weight = int(row.get("weight", "1") or "1")
        except ValueError:
            errors.append("价格/优先级/权重必须为数字")
            input_price = output_price = cache_creation_price = cache_read_price = 0.0
            priority = 0
            weight = 1

        if errors:
            row_errors.append({"row": row_num, "name": name or "(空)", "errors": errors})
            continue

        key = _channel_identity_key(name, base_url)
        if key not in channels_map:
            channels_map[key] = {
                "name": name, "provider": provider, "base_url": base_url,
                "api_key": api_key_val, "priority": priority, "weight": weight,
                "models": [],
            }
        if any(existing["model_name"].casefold() == model_name.casefold() for existing in channels_map[key]["models"]):
            row_errors.append({"row": row_num, "name": name, "errors": [f"同一供应商内的渠道 SKU 名不能重复：{model_name}"]})
            continue
        channels_map[key]["models"].append({
            "model_name": model_name, "upstream_model": upstream_model,
            "public_model_key": public_model_key or None,
            "input_price": input_price, "output_price": output_price,
            "cache_creation_price": cache_creation_price, "cache_read_price": cache_read_price,
        })

    # 检查数据库中已存在的相同渠道身份：供应商名称 + API 地址。
    existing_channels_result = await db.execute(select(Channel.name, Channel.base_url))
    existing_channel_keys = {
        _channel_identity_key(name, base_url)
        for name, base_url in existing_channels_result.all()
    }

    created = []
    skipped = []

    for channel_key, ch_data in channels_map.items():
        if channel_key in existing_channel_keys:
            skipped.append({"name": ch_data["name"], "reason": "相同供应商名称和 API 地址已存在，跳过"})
            continue

        channel = Channel(
            id=str(uuid.uuid4()),
            name=ch_data["name"],
            provider=ch_data["provider"],
            base_url=ch_data["base_url"],
            api_key=ch_data["api_key"],
            priority=ch_data["priority"],
            weight=ch_data["weight"],
        )
        db.add(channel)

        for m in ch_data["models"]:
            db.add(ChannelModel(
                id=str(uuid.uuid4()),
                channel_id=channel.id,
                model_name=m["model_name"],
                upstream_model=m["upstream_model"],
                public_model_key=m["public_model_key"],
                input_price=m["input_price"],
                output_price=m["output_price"],
                cache_creation_price=m["cache_creation_price"],
                cache_read_price=m["cache_read_price"],
            ))

        created.append({
            "name": ch_data["name"],
            "provider": ch_data["provider"],
            "models": len(ch_data["models"]),
            "model_names": [m["model_name"] for m in ch_data["models"]],
        })
        existing_channel_keys.add(channel_key)  # 防止同文件内同一渠道重复创建

    await db.flush()

    return {
        "success": True,
        "summary": {
            "total_rows": row_num if channels_map or row_errors else 0,
            "channels_created": len(created),
            "channels_skipped": len(skipped),
            "row_errors": len(row_errors),
        },
        "created": created,
        "skipped": skipped,
        "errors": row_errors,
    }


@router.get("/models/marketplace")
async def model_marketplace(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """模型市场：只返回已发布模型的详细信息"""
    from app.config import get_settings, now_shanghai
    from app.core.public_model_contract import contract_profile_for_model
    from app.models.published_model import PublishedModel, ModelProvider

    settings = get_settings()

    # 只查已发布的模型
    result = await db.execute(
        select(PublishedModel)
        .where(PublishedModel.is_published == True)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
        )
        .order_by(PublishedModel.model_id)
    )
    published = result.scalars().all()

    items = []
    for pm in published:
        # 找到第一个可用渠道
        active_provider = next(
            (mp for mp in pm.providers if provider_has_usable_channel(mp)),
            None,
        )
        channel = loaded_channel(active_provider) if active_provider else None
        ch_provider = channel.provider if channel else ""
        ch_status = channel.status if channel else "down"
        ch_name = channel.name if channel else ""
        ch_id = channel.id if channel else ""

        public_input = finite_float(pm.effective_sale_input)
        public_output = finite_float(pm.effective_sale_output)
        public_per_request = finite_float(pm.effective_sale_per_request)
        public_per_second = finite_float(pm.effective_sale_per_second)
        cap_input = finite_float(pm.cap_input or pm.price_cap_input)
        cap_output = finite_float(pm.cap_output or pm.price_cap_output)
        cap_per_request = finite_float(pm.cap_per_request or pm.price_cap_request)
        cap_per_second = finite_float(pm.cap_per_second)
        limited_sale_status = pm.limited_sale_status()

        effective_test_status = pm.test_status or "untested"
        # 可调用状态由发布/渠道状态决定；检测状态只作为诊断信息展示，不能把
        # 偶发探活失败的单渠道模型误标成不可用。
        unavailable = (
            not active_provider
            or ch_status == "down"
            or effective_test_status == "failed"
        )

        item = {
            "model_name": pm.model_id,
            "display_name": pm.display_name or pm.model_id,
            "description": pm.description,
            "is_hot": bool(pm.is_hot),
            "provider": ch_provider,
            "category": pm.category or "chat",
            "contract_profile": contract_profile_for_model(pm, active_provider),
            "protocol_profile": active_provider.protocol_profile_resolved if active_provider else None,
            "pricing_mode": pm.pricing_mode or ("request" if public_per_request > 0 else "token"),
            "input_price_cny": round(public_input / 1000, 6),
            "output_price_cny": round(public_output / 1000, 6),
            "price_per_request": public_per_request,
            "price_per_second": public_per_second,
            "normal_input_price_cny": round(finite_float(pm.sale_input or pm.input_price) / 1000, 6),
            "normal_output_price_cny": round(finite_float(pm.sale_output or pm.output_price) / 1000, 6),
            "normal_price_per_request": finite_float(pm.sale_per_request or pm.price_per_request),
            "normal_price_per_second": finite_float(pm.sale_per_second),
            "limited_sale_enabled": pm.limited_sale_enabled,
            "limited_sale_status": limited_sale_status,
            "limited_sale_active": limited_sale_status == "active",
            "limited_sale_starts_at": _iso_shanghai(pm.limited_sale_starts_at),
            "limited_sale_ends_at": _iso_shanghai(pm.limited_sale_ends_at),
            "cap_input_cny": round(cap_input / 1000, 6),
            "cap_output_cny": round(cap_output / 1000, 6),
            "cap_per_request": cap_per_request,
            "cap_per_second": cap_per_second,
            "status": "unavailable" if unavailable else "available",
            "channel_status": ch_status,
            "channel_name": ch_name,
            "channel_id": ch_id,
            "test_status": effective_test_status,
            "test_error": pm.test_error,
            "type_label": {
                "chat": "对话",
                "embedding": "向量",
                "image": "图像",
                "video": "视频",
                "audio": "音频",
                "rerank": "重排序",
                "tts": "语音合成",
                "transcription": "语音识别",
            }.get(pm.category or "chat", pm.category or "模型"),
        }

        items.append(item)

    # 组织模型可见性：普通组织成员只见基线∪附加白名单，管理员/无组织用户全量
    from app.core.model_access import get_visible_model_ids

    visible = await get_visible_model_ids(db, user)
    if visible is not None:
        items = [item for item in items if item["model_name"] in visible]

    return json_safe_value(items)


@router.get("/models/available")
async def list_available_models(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取所有可用模型列表（JWT认证），用于前端 Playground 和文档页"""
    from app.core.model_access import get_visible_model_ids

    models = await ChannelRouter.get_available_models(db)
    visible = await get_visible_model_ids(db, user)
    if visible is not None:
        models = [model for model in models if model.get("id") in visible]
    return models


@router.get("/groups")
async def list_channel_groups(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取所有渠道分组列表"""
    result = await db.execute(select(Channel.group).where(Channel.group.isnot(None)).distinct())
    groups = [r[0] for r in result.all() if r[0]]
    return groups


@router.get("", response_model=list[ChannelResponse])
async def list_channels(
    group: str | None = Query(None, description="按分组过滤"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    query = select(Channel).options(selectinload(Channel.models)).order_by(Channel.priority.desc())
    if group:
        query = query.where(Channel.group == group)
    result = await db.execute(query)
    channels = result.scalars().all()

    now = now_shanghai()
    today_start = datetime(now.year, now.month, now.day)
    seven_days_ago = now - timedelta(days=7)
    channel_ids = [c.id for c in channels]
    today_cost_map: dict[str, float] = {}
    seven_day_cost_map: dict[str, float] = {}
    if channel_ids:
        today_rows = await db.execute(
            select(ChannelCostLog.channel_id, func.coalesce(func.sum(ChannelCostLog.cost_amount), 0.0))
            .where(
                ChannelCostLog.channel_id.in_(channel_ids),
                ChannelCostLog.status == "confirmed",
                ChannelCostLog.created_at >= today_start,
            )
            .group_by(ChannelCostLog.channel_id)
        )
        today_cost_map = {row[0]: finite_float(row[1]) for row in today_rows.all()}

        seven_day_rows = await db.execute(
            select(ChannelCostLog.channel_id, func.coalesce(func.sum(ChannelCostLog.cost_amount), 0.0))
            .where(
                ChannelCostLog.channel_id.in_(channel_ids),
                ChannelCostLog.status == "confirmed",
                ChannelCostLog.created_at >= seven_days_ago,
            )
            .group_by(ChannelCostLog.channel_id)
        )
        seven_day_cost_map = {row[0]: finite_float(row[1]) for row in seven_day_rows.all()}

    return json_safe_value([
        _serialize_channel_response(
            channel,
            today_cost=today_cost_map.get(channel.id, 0.0),
            seven_day_cost=seven_day_cost_map.get(channel.id, 0.0),
        )
        for channel in channels
    ])


@router.post("", response_model=ChannelResponse)
async def create_channel(
    data: ChannelCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    from app.core.model_sync import supports_model_auto_sync

    channel_name = _normalize_channel_name(data.name)
    base_url = _normalize_channel_base_url(data.base_url)
    await _ensure_unique_channel_identity(db, channel_name, base_url)

    # “是否自建”只决定余额监控；模型目录必须按该上游是否真实提供
    # GET /v1/models 单独确认。历史默认：自建资源先关闭，避免无意义 404。
    default_catalog_enabled = (
        data.balance_account_type != "self_hosted"
        and supports_model_auto_sync(data.provider)
    )
    catalog_enabled = (
        bool(data.model_catalog_enabled)
        if data.model_catalog_enabled is not None
        else default_catalog_enabled
    )

    channel = Channel(
        id=str(uuid.uuid4()),
        name=channel_name,
        provider=data.provider,
        base_url=base_url,
        api_key=data.api_key,
        priority=data.priority,
        weight=data.weight,
        rate_limit=data.rate_limit,
        daily_limit=data.daily_limit,
        max_failures=data.max_failures,
        balance=data.balance,
        balance_account_type=data.balance_account_type,
        balance_monitoring_mode=data.balance_monitoring_mode,
        balance_unit=data.balance_unit,
        balance_sync_interval_seconds=data.balance_sync_interval_seconds,
        reported_balance=data.reported_balance,
        reported_balance_currency=data.reported_balance_currency,
        reported_balance_source=data.reported_balance_source,
        low_balance_threshold=data.low_balance_threshold,
        critical_balance_threshold=data.critical_balance_threshold,
        balance_check_enabled=data.balance_check_enabled,
        auto_disable_on_exhausted=data.auto_disable_on_exhausted,
        extra_config=data.extra_config,
        description=data.description,
        group=data.group,
        tags=data.tags,
        max_concurrency=data.max_concurrency,
        timeout_seconds=data.timeout_seconds,
        error_rate_threshold=data.error_rate_threshold,
        cooldown_seconds=data.cooldown_seconds,
        model_catalog_enabled=catalog_enabled,
        auto_sync_enabled=bool(data.auto_sync_enabled and supports_model_auto_sync(data.provider, catalog_enabled)),
        sync_interval_seconds=data.sync_interval_seconds,
        sync_remove_stale=data.sync_remove_stale,
        pricing_sync_enabled=data.pricing_sync_enabled,
    )
    if channel.reported_balance is not None:
        channel.reported_balance_updated_at = now_shanghai()
        if channel.balance_monitoring_mode == "manual":
            channel.reported_balance_source = "manual"
    normalize_channel_balance_configuration(channel)
    if channel.balance_monitoring_mode == BALANCE_MONITORING_API_SYNC and not supports_balance_api_sync(channel):
        raise HTTPException(status_code=422, detail="当前渠道尚未接入官方余额接口，请选择人工维护或不监控")
    refresh_channel_balance(channel)
    db.add(channel)

    initial_sku_names: set[str] = set()
    for m in data.models:
        model_name = _normalize_sku_name(m.model_name)
        normalized_name = model_name.casefold()
        if normalized_name in initial_sku_names:
            raise HTTPException(status_code=409, detail=f"同一供应商内的渠道 SKU 名不能重复：{model_name}")
        initial_sku_names.add(normalized_name)
        fixed_parameters, allowed_parameters = _normalize_sku_parameters(
            m.fixed_parameters, m.allowed_parameters,
        )
        endpoint_type, protocol_profile = _normalize_channel_model_endpoint_and_profile(
            channel,
            m.upstream_model,
            m.endpoint_type,
            m.protocol_profile,
        )
        validate_protocol_profile_endpoint(endpoint_type, protocol_profile)
        pricing_mode = _normalize_channel_pricing_mode(
            m.pricing_mode,
            price_per_request=m.price_per_request,
            price_per_second=m.price_per_second,
        )
        validate_sku_profile_configuration(protocol_profile, pricing_mode, fixed_parameters, allowed_parameters)
        cm = ChannelModel(
            id=str(uuid.uuid4()),
            channel_id=channel.id,
            model_name=model_name,
            upstream_model=m.upstream_model,
            public_model_key=_normalize_public_model_key(m.public_model_key),
            pricing_mode=pricing_mode,
            input_price=m.input_price,
            output_price=m.output_price,
            cache_creation_price=m.cache_creation_price,
            cache_read_price=m.cache_read_price,
            price_per_request=m.price_per_request,
            price_per_second=m.price_per_second,
            price_source=_manual_channel_price_source(m.model_dump(), m.price_source),
            fallback_priority=m.fallback_priority,
            endpoint_type=endpoint_type,
            protocol_profile=protocol_profile,
            test_payload=m.test_payload,
            fixed_parameters=fixed_parameters,
            allowed_parameters=allowed_parameters,
        )
        db.add(cm)

    await db.flush()
    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()

    result = await db.execute(
        select(Channel).where(Channel.id == channel.id).options(selectinload(Channel.models))
    )
    return _serialize_channel_response(result.scalar_one())


@router.post("/batch")
async def batch_channel_action(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """批量操作渠道: enable/disable/delete/test"""
    action = data.get("action")
    channel_ids = data.get("channel_ids", [])

    if action not in ("enable", "disable", "delete", "test"):
        raise HTTPException(status_code=400, detail="无效操作，支持: enable, disable, delete, test")
    if not channel_ids:
        raise HTTPException(status_code=400, detail="请选择至少一个渠道")

    result = await db.execute(
        select(Channel).where(Channel.id.in_(channel_ids)).options(selectinload(Channel.models))
    )
    channels_list = result.scalars().all()

    found_ids = {ch.id for ch in channels_list}
    success = 0
    failed = 0
    errors = []

    for ch in channels_list:
        try:
            if action == "enable":
                ch.is_active = True
                success += 1
            elif action == "disable":
                ch.is_active = False
                success += 1
            elif action == "delete":
                from sqlalchemy import text as sa_text
                from app.models.published_model import ModelProvider
                await db.execute(
                    sa_text("UPDATE usage_logs SET channel_id = NULL WHERE channel_id = :cid"),
                    {"cid": ch.id},
                )
                mp_result = await db.execute(
                    select(ModelProvider).where(ModelProvider.channel_id == ch.id)
                )
                for mp in mp_result.scalars().all():
                    await db.delete(mp)
                await db.delete(ch)
                success += 1
            elif action == "test":
                if not ch.models:
                    errors.append({"id": ch.id, "name": ch.name, "error": "渠道没有配置模型"})
                    failed += 1
                    continue
                test_model = ch.models[0]
                from app.providers import get_provider
                provider = get_provider(ch, test_model)
                start = time.time()
                try:
                    await provider.chat_completions({
                        "model": test_model.model_name,
                        "messages": [{"role": "user", "content": "hi"}],
                        # 思考模型需要为思考预留 token，否则渠道测试必然空正文
                        "max_tokens": 512,
                    })
                    success += 1
                except Exception as e:
                    errors.append({"id": ch.id, "name": ch.name, "error": str(e)})
                    failed += 1
        except Exception as e:
            errors.append({"id": ch.id, "name": ch.name, "error": str(e)})
            failed += 1

    for cid in channel_ids:
        if cid not in found_ids:
            errors.append({"id": cid, "name": "未知", "error": "渠道不存在"})
            failed += 1

    await db.flush()
    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    return {"success": success, "failed": failed, "errors": errors}


@router.put("/{channel_id}", response_model=ChannelResponse)
async def update_channel(
    channel_id: str,
    data: ChannelUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    from app.core.model_sync import model_auto_sync_unsupported_message, supports_model_auto_sync

    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).options(selectinload(Channel.models))
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    updated_fields = data.model_dump(exclude_unset=True)
    if "name" in updated_fields:
        updated_fields["name"] = _normalize_channel_name(updated_fields["name"])
    if "base_url" in updated_fields:
        updated_fields["base_url"] = _normalize_channel_base_url(updated_fields["base_url"])
    target_name = updated_fields.get("name", channel.name)
    target_base_url = updated_fields.get("base_url", channel.base_url)
    await _ensure_unique_channel_identity(
        db,
        target_name,
        target_base_url,
        exclude_channel_id=channel_id,
    )
    # DMX 凭证不回传前端。若提交的是部分凭证补丁，应与现有配置合并，不能
    # 因仅保存优先级、并发等普通设置而把原有系统令牌或用户 ID 清空。
    if "extra_config" in updated_fields:
        incoming_extra_config = updated_fields.pop("extra_config")
        channel.extra_config = _merge_channel_extra_config(channel, incoming_extra_config)
    for field, value in updated_fields.items():
        setattr(channel, field, value)
    if not supports_model_auto_sync(channel):
        channel.auto_sync_enabled = False
        if "auto_sync_enabled" in updated_fields:
            channel.sync_status = model_auto_sync_unsupported_message(channel)
    if "reported_balance" in updated_fields:
        channel.reported_balance_updated_at = now_shanghai()
        channel.reported_balance_source = channel.reported_balance_source or "manual"
    normalize_channel_balance_configuration(channel)
    if channel.balance_monitoring_mode == BALANCE_MONITORING_API_SYNC and not supports_balance_api_sync(channel):
        raise HTTPException(status_code=422, detail="当前渠道尚未接入官方余额接口，请选择人工维护或不监控")
    refresh_channel_balance(channel)

    await db.flush()
    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    return _serialize_channel_response(channel)


@router.delete("/{channel_id}")
async def delete_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    # 先将关联的 usage_logs 的 channel_id 置空，避免外键约束冲突
    from sqlalchemy import text as sa_text, update
    await db.execute(
        sa_text("UPDATE usage_logs SET channel_id = NULL WHERE channel_id = :cid"),
        {"cid": channel_id},
    )
    # channel_cost_logs.provider_id 的外键没有 ON DELETE 动作，必须先置空。
    # 否则删除 ModelProvider 时外键违规会在后续查询的 autoflush 里抛出，
    # 下面 try 里的 db.flush() 根本接不到，直接变成 500。
    await db.execute(
        sa_text(
            "UPDATE channel_cost_logs SET provider_id = NULL "
            "WHERE provider_id IN (SELECT id FROM model_providers WHERE channel_id = :cid)"
        ),
        {"cid": channel_id},
    )
    # 删除关联的 ModelProvider 绑定
    from app.models.published_model import ModelProvider
    mp_result = await db.execute(
        select(ModelProvider).where(ModelProvider.channel_id == channel_id)
    )
    for mp in mp_result.scalars().all():
        await db.delete(mp)

    await db.delete(channel)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="该渠道仍被其他数据引用，无法删除。请先在「使用记录 / 任务中心」确认相关历史数据，或选择停用渠道。",
        )
    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    return {"message": "删除成功"}


@router.post("/{channel_id}/models")
async def add_channel_models(
    channel_id: str,
    data: list[dict],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    added = []
    requested_names: set[str] = set()
    for m in data:
        model_name = _normalize_sku_name(m.get("model_name"))
        normalized_name = model_name.casefold()
        if normalized_name in requested_names:
            raise HTTPException(status_code=409, detail=f"同一批次的渠道 SKU 名不能重复：{model_name}")
        requested_names.add(normalized_name)
        await _ensure_unique_channel_sku_name(db, channel_id, model_name)
        fixed_parameters, allowed_parameters = _normalize_sku_parameters(
            m.get("fixed_parameters"), m.get("allowed_parameters"),
        )
        endpoint_type, protocol_profile = _normalize_channel_model_endpoint_and_profile(
            channel,
            m.get("upstream_model"),
            m.get("endpoint_type"),
            m.get("protocol_profile"),
        )
        validate_protocol_profile_endpoint(endpoint_type, protocol_profile)
        pricing_mode = _normalize_channel_pricing_mode(
            m.get("pricing_mode"),
            price_per_request=m.get("price_per_request", 0),
            price_per_second=m.get("price_per_second", 0),
        )
        validate_sku_profile_configuration(protocol_profile, pricing_mode, fixed_parameters, allowed_parameters)
        cm = ChannelModel(
            id=str(uuid.uuid4()),
            channel_id=channel_id,
            model_name=model_name,
            upstream_model=m["upstream_model"],
            public_model_key=_normalize_public_model_key(m.get("public_model_key")),
            pricing_mode=pricing_mode,
            input_price=m.get("input_price", 0),
            output_price=m.get("output_price", 0),
            cache_creation_price=m.get("cache_creation_price", 0),
            cache_read_price=m.get("cache_read_price", 0),
            price_per_request=m.get("price_per_request", 0),
            price_per_second=m.get("price_per_second", 0),
            price_source=_manual_channel_price_source(m, m.get("price_source")),
            endpoint_type=endpoint_type,
            protocol_profile=protocol_profile,
            test_payload=m.get("test_payload"),
            fixed_parameters=fixed_parameters,
            allowed_parameters=allowed_parameters,
            # 手工添加的模型默认不参加目录缺失判定，避免供应商私有别名被通用 /v1/models 误隔离。
            availability_tracking=False,
            availability_status="manual",
            availability_reason="管理员手工添加，不参与上游目录缺失检查",
        )
        db.add(cm)
        added.append(cm)

    await db.flush()
    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    return {"message": f"已添加 {len(added)} 个模型"}


@router.get("/{channel_id}/models-with-bindings")
async def get_channel_models_with_bindings(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取渠道模型列表，含已绑定的发布模型信息"""
    from app.models.published_model import PublishedModel, ModelProvider

    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).options(selectinload(Channel.models))
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    # 查询该渠道的所有 ModelProvider 绑定
    mp_result = await db.execute(
        select(ModelProvider)
        .where(ModelProvider.channel_id == channel_id)
        .options(selectinload(ModelProvider.published_model))
    )
    providers = mp_result.scalars().all()

    # 新绑定按 channel_model_id 精确关联；历史数据才按 upstream_model 回退。
    binding_by_channel_model_id: dict[str, dict[str, str | None]] = {}
    legacy_binding_by_upstream: dict[str, dict[str, str | None]] = {}
    for mp in providers:
        if mp.published_model:
            binding = {
                "model_id": mp.published_model.model_id,
                "display_name": mp.published_model.display_name,
            }
            if mp.channel_model_id:
                binding_by_channel_model_id[mp.channel_model_id] = binding
            else:
                legacy_binding_by_upstream[mp.upstream_model] = binding

    models = []
    for cm in channel.models:
        binding = binding_by_channel_model_id.get(cm.id) or legacy_binding_by_upstream.get(cm.upstream_model)
        resolved_endpoint_type, resolved_protocol_profile = _normalize_channel_model_endpoint_and_profile(
            channel,
            cm.upstream_model,
            cm.endpoint_type,
            cm.protocol_profile,
        )
        models.append({
            "id": cm.id,
            "model_name": cm.model_name,
            "upstream_model": cm.upstream_model,
            "public_model_key": cm.public_model_key,
            "input_price": cm.input_price,
            "output_price": cm.output_price,
            "cache_creation_price": cm.cache_creation_price,
            "cache_read_price": cm.cache_read_price,
            "pricing_mode": _normalize_channel_pricing_mode(
                cm.pricing_mode,
                price_per_request=cm.price_per_request,
                price_per_second=cm.price_per_second,
            ),
            "price_per_request": cm.price_per_request,
            "price_per_second": cm.price_per_second,
            "is_active": cm.is_active,
            "price_source": cm.price_source,
            "endpoint_type": resolved_endpoint_type,
            "protocol_profile": resolved_protocol_profile,
            "test_payload": cm.test_payload,
            "test_status": cm.test_status,
            "test_latency_ms": cm.test_latency_ms,
            "test_error": cm.test_error,
            "tested_at": cm.tested_at.isoformat() if cm.tested_at else None,
            "fixed_parameters": cm.fixed_parameters,
            "allowed_parameters": cm.allowed_parameters,
            "availability_tracking": bool(cm.availability_tracking),
            "availability_status": cm.availability_status or ("active" if cm.is_active else "isolated"),
            "last_seen_at": cm.last_seen_at,
            "missing_since": cm.missing_since,
            "missing_sync_count": int(cm.missing_sync_count or 0),
            "availability_reason": cm.availability_reason,
            # bound_to is the public API model ID; the display name is returned
            # separately so the admin UI can show a human-friendly label without
            # losing the exact API identifier needed for troubleshooting.
            "bound_to": binding.get("model_id") if binding else None,
            "bound_display_name": binding.get("display_name") if binding else None,
        })

    return {"channel_id": channel_id, "channel_name": channel.name, "models": models}


@router.post("/{channel_id}/models/{model_id}/availability")
async def update_channel_model_availability(
    channel_id: str,
    model_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """手动处置某条渠道模型目录状态。

    这里仅修改当前渠道模型映射。即使隔离，也不会删除模型、修改对外售价或影响其他渠道。
    """
    action = str(data.get("action") or "").strip().lower()
    allowed = {"isolate", "restore", "manual", "track"}
    if action not in allowed:
        raise HTTPException(status_code=400, detail="不支持的目录状态操作")

    channel_result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = channel_result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    from app.core.model_sync import model_auto_sync_unsupported_message, supports_model_auto_sync
    if not supports_model_auto_sync(channel):
        raise HTTPException(status_code=422, detail=model_auto_sync_unsupported_message(channel))

    result = await db.execute(
        select(ChannelModel).where(ChannelModel.id == model_id, ChannelModel.channel_id == channel_id)
    )
    cm = result.scalar_one_or_none()
    if not cm:
        raise HTTPException(status_code=404, detail="模型不存在")

    if action == "isolate":
        cm.is_active = False
        cm.availability_tracking = False
        cm.availability_status = "isolated"
        cm.availability_reason = "管理员手动隔离；当前渠道不会再路由此模型"
    elif action == "restore":
        cm.is_active = True
        cm.missing_sync_count = 0
        cm.missing_since = None
        cm.availability_status = "active" if cm.availability_tracking else "manual"
        cm.availability_reason = (
            None
            if cm.availability_tracking
            else "管理员手工恢复，保持手工维护，不参与上游目录缺失检查"
        )
    elif action == "manual":
        cm.is_active = True
        cm.availability_tracking = False
        cm.availability_status = "manual"
        cm.missing_sync_count = 0
        cm.missing_since = None
        cm.availability_reason = "管理员手工维护，不参与上游目录缺失检查"
    else:  # track
        cm.is_active = True
        cm.availability_tracking = True
        cm.availability_status = "active"
        cm.missing_sync_count = 0
        cm.missing_since = None
        cm.availability_reason = "已纳入上游目录管理，等待下一次同步确认"

    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    await db.flush()
    return {
        "message": {
            "isolate": "已隔离当前渠道映射",
            "restore": "已恢复当前渠道映射",
            "manual": "已改为手工维护",
            "track": "已纳入上游目录管理",
        }[action]
    }


@router.delete("/{channel_id}/models/{model_id}")
async def delete_channel_model(
    channel_id: str,
    model_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(
        select(ChannelModel).where(ChannelModel.id == model_id, ChannelModel.channel_id == channel_id)
    )
    cm = result.scalar_one_or_none()
    if not cm:
        raise HTTPException(status_code=404, detail="模型不存在")
    from app.models.published_model import ModelProvider
    binding_result = await db.execute(
        select(ModelProvider.id).where(ModelProvider.channel_model_id == cm.id)
    )
    if binding_result.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="该渠道 SKU 已绑定到发布模型，请先在模型管理中解除绑定")
    await db.delete(cm)
    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    return {"message": "删除成功"}


@router.put("/{channel_id}/models/{model_id}")
async def update_channel_model(
    channel_id: str,
    model_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(
        select(ChannelModel).where(ChannelModel.id == model_id, ChannelModel.channel_id == channel_id)
    )
    cm = result.scalar_one_or_none()
    if not cm:
        raise HTTPException(status_code=404, detail="模型不存在")
    channel_result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = channel_result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    allowed_fields = {
        "model_name", "upstream_model", "public_model_key", "input_price", "output_price",
        "cache_creation_price", "cache_read_price",
        "pricing_mode", "price_per_request", "price_per_second", "price_source", "is_active",
        "endpoint_type", "protocol_profile", "test_payload",
        "fixed_parameters", "allowed_parameters",
    }
    for key, value in data.items():
        if key in allowed_fields:
            setattr(cm, key, value)

    cm.model_name = _normalize_sku_name(cm.model_name)
    await _ensure_unique_channel_sku_name(db, channel_id, cm.model_name, exclude_model_id=cm.id)
    cm.pricing_mode = _normalize_channel_pricing_mode(
        cm.pricing_mode,
        price_per_request=cm.price_per_request,
        price_per_second=cm.price_per_second,
    )
    cm.price_source = _manual_channel_price_source(data, cm.price_source)
    cm.endpoint_type, cm.protocol_profile = _normalize_channel_model_endpoint_and_profile(
        channel,
        cm.upstream_model,
        cm.endpoint_type,
        cm.protocol_profile,
    )
    validate_protocol_profile_endpoint(cm.endpoint_type, cm.protocol_profile)
    cm.public_model_key = _normalize_public_model_key(cm.public_model_key)
    cm.fixed_parameters, cm.allowed_parameters = _normalize_sku_parameters(
        cm.fixed_parameters,
        cm.allowed_parameters,
    )
    validate_sku_profile_configuration(
        cm.protocol_profile,
        cm.pricing_mode,
        cm.fixed_parameters,
        cm.allowed_parameters,
    )

    from app.core.cache import invalidate_channel_cache
    invalidate_channel_cache()
    await db.flush()
    return {"message": "模型更新成功"}


@router.post("/{channel_id}/reset-status")
async def reset_channel_status(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """手动将渠道状态重置为 active（用于修复后强制恢复）"""
    result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")
    channel.status = "active"
    channel.consecutive_failures = 0
    channel.auto_disabled_at = None
    await db.flush()
    return {"message": "渠道状态已重置为正常"}


@router.post("/{channel_id}/test")
async def test_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).options(selectinload(Channel.models))
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")
    if not channel.models:
        return {"status": "error", "message": "渠道没有配置模型"}

    test_model = _select_channel_test_model(channel)

    start = time.time()
    try:
        category, _ = await _probe_channel_model(channel, test_model)
        latency = int((time.time() - start) * 1000)
        return {
            "status": "ok",
            "latency_ms": latency,
            "model": test_model.upstream_model,
            "category": category,
            "message": (
                "可灵原厂路径与鉴权校验完成；为避免消耗额度，未创建图片任务"
                if _is_kling_native_image_channel(
                    channel,
                    normalize_endpoint_type(test_model.endpoint_type, test_model.upstream_model, category),
                    test_model.protocol_profile,
                ) else None
            ),
        }
    except Exception as e:
        latency = int((time.time() - start) * 1000)
        return {"status": "error", "latency_ms": latency, "message": _format_probe_error(e)}


# ============ Channel Model Sync (渠道模型同步) ============


@router.post("/{channel_id}/sync")
async def sync_channel_models_endpoint(
    channel_id: str,
    _: User = Depends(require_super_admin),
):
    """手动校验已录入且纳入目录管理的渠道模型。"""
    from app.core.model_sync import sync_single_channel
    return await sync_single_channel(channel_id)


@router.post("/{channel_id}/models/catalog-preview")
async def preview_channel_model_catalog_endpoint(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """只读浏览上游模型目录；不会写入渠道模型、成本或发布配置。"""
    result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    from app.core.model_sync import preview_channel_model_catalog
    try:
        return await preview_channel_model_catalog(db, channel)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{channel_id}/models/import-from-catalog")
async def import_channel_model_catalog_endpoint(
    channel_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """导入管理员明确勾选的上游模型 ID，不自动发布或路由。"""
    result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    selected_model_ids = data.get("upstream_models") or []
    if not isinstance(selected_model_ids, list):
        raise HTTPException(status_code=422, detail="upstream_models 必须是模型 ID 数组")

    from app.core.model_sync import import_selected_catalog_models
    try:
        imported = await import_selected_catalog_models(db, channel, selected_model_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if imported.get("imported"):
        from app.core.cache import invalidate_channel_cache
        invalidate_channel_cache()
    return {
        "message": f"已导入 {imported['imported']} 个模型；请逐项确认调用档案和实际渠道成本后再绑定发布",
        **imported,
    }


@router.post("/sync-all")
async def sync_all_channels_endpoint(
    _: User = Depends(require_super_admin),
):
    """手动校验所有开启了定时目录校验的渠道（跳过间隔检查）。"""
    from app.core.model_sync import sync_all_channels
    return await sync_all_channels(force=True)


# ============ Channel Speed Test (渠道测速) ============

async def _speed_test_one(channel: Channel) -> dict:
    """对单个渠道执行测速，返回结果字典"""
    if not channel.models:
        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "model": None,
            "latency_ms": 0,
            "ttft_ms": 0,
            "status": "error",
            "error": "渠道没有配置模型",
        }

    test_model = _select_channel_test_model(channel)

    start = time.time()
    ttft = 0
    try:
        category, ttft = await _probe_channel_model(
            channel,
            test_model,
            stream_chat=_guess_channel_model_category(test_model) == "chat",
        )
        latency = int((time.time() - start) * 1000)
        if ttft == 0:
            ttft = latency

        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "model": test_model.upstream_model,
            "category": category,
            "latency_ms": latency,
            "ttft_ms": ttft,
            "status": "ok",
            "error": None,
        }
    except Exception as e:
        latency = int((time.time() - start) * 1000)
        return {
            "channel_id": channel.id,
            "channel_name": channel.name,
            "model": test_model.upstream_model if test_model else None,
            "latency_ms": latency,
            "ttft_ms": 0,
            "status": "error",
            "error": _format_probe_error(e),
        }


@router.post("/speed-test")
async def speed_test_all(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """对所有活跃渠道同时进行测速"""
    result = await db.execute(
        select(Channel)
        .where(Channel.is_active == True)
        .options(selectinload(Channel.models))
    )
    channels = result.scalars().all()

    if not channels:
        return []

    # Run all speed tests concurrently
    tasks = [_speed_test_one(ch) for ch in channels]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Process results
    final = []
    for r in results:
        if isinstance(r, Exception):
            final.append({"status": "error", "error": str(r)})
        else:
            final.append(r)

    # Sort by latency (successful ones first, then errors)
    final.sort(key=lambda x: (0 if x["status"] == "ok" else 1, x.get("latency_ms", 99999)))
    return final


@router.post("/{channel_id}/speed-test")
async def speed_test_single(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """对单个渠道执行测速"""
    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).options(selectinload(Channel.models))
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")
    return await _speed_test_one(channel)


# ============ Channel Balance Query (渠道余额查询) ============
@router.get("/{channel_id}/balance")
async def query_channel_balance(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """查询单个渠道的上游余额"""
    result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")
    normalize_channel_balance_configuration(channel)
    if channel.balance_monitoring_mode != BALANCE_MONITORING_API_SYNC:
        raise HTTPException(status_code=400, detail="该渠道未启用官方 API 余额同步")
    if not supports_balance_api_sync(channel):
        raise HTTPException(status_code=400, detail="当前渠道尚未接入官方余额接口")

    balance_info = await refresh_official_balance(channel)
    await db.flush()

    return {
        "channel_id": channel.id,
        "channel_name": channel.name,
        **balance_info,
    }


@router.post("/check-balances")
async def check_all_balances(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """批量查询已开启并已适配官方余额接口的渠道。"""
    result = await db.execute(
        select(Channel).where(Channel.balance_monitoring_mode == BALANCE_MONITORING_API_SYNC)
    )
    channels = result.scalars().all()

    async def _check_one(ch: Channel):
        if not supports_balance_api_sync(ch):
            info = {
                "status": "error",
                "message": "当前渠道尚未接入官方余额接口",
                "balance": None,
            }
        else:
            info = await refresh_official_balance(ch)
        return {
            "channel_id": ch.id,
            "channel_name": ch.name,
            "provider": ch.provider,
            **info,
        }

    tasks = [_check_one(ch) for ch in channels]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    final = []
    for i, r in enumerate(results):
        if isinstance(r, Exception):
            final.append({
                "channel_id": channels[i].id,
                "channel_name": channels[i].name,
                "status": "error",
                "message": str(r),
                "balance": None,
            })
        else:
            final.append(r)

    await db.flush()
    return final


# ============ Channel Clone (渠道克隆) ============

@router.post("/{channel_id}/clone", response_model=ChannelResponse)
async def clone_channel(
    channel_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """克隆渠道，深拷贝所有配置和模型"""
    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).options(selectinload(Channel.models))
    )
    channel = result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    new_channel = Channel(
        id=str(uuid.uuid4()),
        name=f"{channel.name} (副本)",
        provider=channel.provider,
        base_url=channel.base_url,
        api_key=channel.api_key,
        group=channel.group,
        tags=channel.tags[:] if channel.tags else None,
        priority=channel.priority,
        weight=channel.weight,
        rate_limit=channel.rate_limit,
        daily_limit=channel.daily_limit,
        max_failures=channel.max_failures,
        balance=None,
        balance_account_type=channel.balance_account_type,
        # 副本没有独立余额账户，默认不继承自动同步与余额路由保护，避免重复读取同一账户。
        balance_monitoring_mode="disabled",
        balance_unit=channel.balance_unit or channel.reported_balance_currency or "CNY",
        balance_sync_interval_seconds=channel.balance_sync_interval_seconds or 1800,
        reported_balance=None,
        reported_balance_currency=channel.reported_balance_currency or "CNY",
        low_balance_threshold=channel.low_balance_threshold,
        critical_balance_threshold=channel.critical_balance_threshold,
        balance_check_enabled=False,
        auto_disable_on_exhausted=False,
        max_concurrency=channel.max_concurrency,
        timeout_seconds=channel.timeout_seconds,
        error_rate_threshold=channel.error_rate_threshold,
        cooldown_seconds=channel.cooldown_seconds,
        extra_config=channel.extra_config.copy() if channel.extra_config else None,
        description=channel.description,
    )
    db.add(new_channel)

    for m in channel.models:
        db.add(ChannelModel(
            id=str(uuid.uuid4()),
            channel_id=new_channel.id,
            model_name=m.model_name,
            upstream_model=m.upstream_model,
            public_model_key=m.public_model_key,
            input_price=m.input_price,
            output_price=m.output_price,
            cache_creation_price=m.cache_creation_price,
            cache_read_price=m.cache_read_price,
            is_active=m.is_active,
        ))

    await db.flush()

    result = await db.execute(
        select(Channel).where(Channel.id == new_channel.id).options(selectinload(Channel.models))
    )
    return _serialize_channel_response(result.scalar_one())
