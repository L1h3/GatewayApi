"""OpenAI Responses API 格式支持

支持两种模式：
1. Chat 模型：将 Responses 格式转为 chat/completions 调用
2. 视频模型：直接转发到上游 /v1/responses（异步任务）
"""

import ipaddress
import json
import time
import uuid
import logging
import mimetypes
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, File, Form
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.billing import get_media_generation_limit
from app.core.channel_visibility import attach_actual_channel_name
from app.core.media_task_limits import (
    acquire_media_submit_slot,
    check_media_task_capacity,
    release_media_submit_slot,
)
from app.core.model_availability import (
    has_non_empty_chat_output,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
    mark_model_runtime_unavailable,
)
from app.core.router import ChannelRouter, release_concurrency
from app.core.request_id import normalize_request_id
from app.core.rate_limiter import check_rate_limit, check_media_rate_limit
from app.core.runtime_config import get_runtime_float_config
from app.core.upstream_headers import bearer_auth_headers
from app.core.user_errors import concise_model_error, model_recheck_guidance
from app.core.model_provider_utils import apply_sku_fixed_parameters
from app.models.api_key import ApiKey
from app.models.channel import Channel
from app.models.published_model import ModelProvider, PublishedModel
from app.models.task import AsyncTask
from app.core.channel_costs import create_channel_cost_log
from app.core.model_protocols import (
    is_async_image_profile,
    is_async_media_profile,
    is_kling_image_profile,
    is_vidu_media_profile,
)
from app.core.public_model_contract import contract_profile_for_model, normalize_public_request
from app.providers import get_provider
from app.config import TZ_SHANGHAI, get_settings, now_shanghai

logger = logging.getLogger(__name__)
router = APIRouter()

_MEDIA_UPLOAD_IMAGE_MAX_BYTES = 30 * 1024 * 1024
_MEDIA_UPLOAD_VIDEO_MAX_BYTES = 50 * 1024 * 1024
_PLAYGROUND_BROWSER_LOCAL_POLICY = "browser_local"
_EXTERNAL_ONLY_STORAGE_POLICY = "external_only"
_PLATFORM_CACHE_STORAGE_POLICY = "platform_cache"
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_PLAYGROUND_MEDIA_PUBLIC_PATH = "/v1/responses/media"
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".m4v", ".mkv"}
_MEDIA_SUBMIT_LEASE_SECONDS = 120


async def _task_channel_for_super_admin(
    db: AsyncSession,
    *,
    api_key: ApiKey,
    task: AsyncTask | None,
) -> Channel | None:
    """仅允许超级管理员从已提交任务反查实际渠道。"""
    if getattr(getattr(api_key, "user", None), "role", None) != "super_admin":
        return None
    if not task or not task.channel_id:
        return None
    return await db.get(Channel, task.channel_id)


# ── 视频模型检测 ──

def _is_video_model(model_name: str, category: str | None) -> bool:
    return category == "video"


def _is_sync_image_model(category: str | None, contract_profile: str | None) -> bool:
    return str(category or "").strip().lower() == "image" and not is_async_image_profile(contract_profile)


async def _submit_native_media_task(body: dict, channel, channel_model) -> dict | None:
    """按模型绑定的原生媒体档案提交任务，未命中时返回 ``None``。

    这里刻意不按模型名称猜测。只有渠道和绑定同时明确为已实现的原生媒体
    档案时，才交由对应 Provider 处理，避免把普通兼容渠道错发到原厂端点。
    """
    profile = getattr(channel_model, "protocol_profile_resolved", None) or getattr(
        channel_model, "protocol_profile", None
    )
    provider_name = getattr(channel, "provider", None)
    if provider_name == "vidu" and is_vidu_media_profile(profile):
        return await get_provider(channel, channel_model).submit_media_task(body)
    if provider_name == "kling" and is_kling_image_profile(profile):
        return await get_provider(channel, channel_model).submit_media_task(body)
    return None


def _is_get_query(model_name: str) -> bool:
    """检测是否为 -get 查询请求（如 wan2.6-get, sora-get）"""
    return model_name.endswith("-get")


def _playground_storage_policy(request: Request | None, body: dict | None) -> str:
    header_policy = ""
    if request is not None:
        header_policy = request.headers.get("X-Playground-Storage-Policy", "")
    metadata = (body or {}).get("metadata") if isinstance(body, dict) else {}
    if not isinstance(metadata, dict):
        metadata = {}
    policy = header_policy or metadata.get("playground_storage_policy") or (body or {}).get("playground_storage_policy")
    return str(policy or "").strip().lower()


def _should_cache_video_to_platform(request: Request | None, body: dict | None) -> bool:
    return bool(
        get_settings().PLATFORM_MEDIA_CACHE_ENABLED
        and _playground_storage_policy(request, body) == _PLATFORM_CACHE_STORAGE_POLICY
    )


def _video_resolution_from_size(size: object) -> str | None:
    """从通用 size 字段推断视频清晰度，避免把 size 原样传给只接受 resolution 的上游。"""
    raw = str(size or "").lower().replace("*", "x")
    if not raw:
        return None
    if "1080" in raw:
        return "1080p"
    if "720" in raw:
        return "720p"
    if "540" in raw:
        return "540p"
    return None


def _build_dmx_vidu_text2video_parameters(params: dict) -> dict:
    """DMX Vidu 文生视频只透传明确支持的视频规格字段。

    测试广场和平台统一入参里会有一些给其他能力用的通用字段，例如
    size、watermark、wm_url。DMX 的 Vidu Responses 转发对未知字段比较
    敏感，原样透传会导致“请求参数校验失败”，因此这里收窄为视频任务
    的稳定字段。
    """
    normalized = dict(params or {})
    resolution = normalized.get("resolution") or _video_resolution_from_size(normalized.get("size"))
    ratio = normalized.get("aspect_ratio") or normalized.get("ratio")

    result: dict = {}
    if resolution not in (None, ""):
        result["resolution"] = resolution
    if normalized.get("duration") not in (None, ""):
        result["duration"] = normalized["duration"]
    if ratio not in (None, ""):
        result["aspect_ratio"] = ratio
    if normalized.get("seed") not in (None, ""):
        result["seed"] = normalized["seed"]
    return result


def _build_video_request(body: dict, upstream_model: str, protocol_profile: str | None = None) -> dict:
    """根据模型系列构建正确的上游请求格式

    Playground 统一发送:
      {model, input: {prompt}, parameters: {size, duration, ...}}

    不同模型需要:
      wan:      {model, input: {prompt, ...}, parameters: {size, duration, ...}}
      seedance: {model, input: [{type:"text", text:"..."}], resolution, ratio, duration, ...}
      sora:     {model, input: [{type:"message", role:"user", content:"..."}], size, ...}
    """
    n = upstream_model.lower()

    # 提取通用参数
    raw_input = body.get("input", "")
    params = body.get("parameters", {}) or {}
    prompt = _extract_video_prompt(raw_input)

    # ── DMX Responses 图片任务 ──
    # Wan 等 DMX 图像接口使用 Responses，但输入放在 input.messages；
    # 返回体直接带图片 URL，没有上游 task_id。
    if protocol_profile == "dmx_responses_image":
        upstream_params = dict(params)
        if "n" not in upstream_params:
            upstream_params["n"] = 1
        if "size" in upstream_params and upstream_params["size"] not in (None, ""):
            upstream_params["size"] = str(upstream_params["size"]).lower().replace("x", "*")
        elif "size" not in upstream_params:
            upstream_params["size"] = "1280*1280"
        if "watermark" not in upstream_params:
            upstream_params["watermark"] = True
        if "prompt_extend" not in upstream_params:
            upstream_params["prompt_extend"] = True
        result = {
            "model": upstream_model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [{"text": prompt}],
                    }
                ],
            },
            "parameters": upstream_params,
        }
        return result

    # ── DMX 转发的 Vidu 文生视频 ──
    # 用户始终使用平台的 Vidu 文生视频字段；DMX 这一渠道需要的是其
    # Responses 兼容格式。显式列出此分支，避免把通用 responses_default
    # 误当成已经验证过的 Vidu 媒体适配方式。
    if protocol_profile == "dmx_vidu_text2video":
        result = {
            "model": upstream_model,
            # DMX 的 Vidu Responses 实现将 input 定义为字符串，而不是
            # OpenAI Responses 常见的内容项数组。这里必须按其实际上游
            # 契约提交，否则会被 Go 的 JSON 解码直接以 400 拒绝。
            "input": prompt,
        }
        result.update(_build_dmx_vidu_text2video_parameters(params))
        return result

    # ── seedance 系列 ──
    if "seedance" in n:
        result = {
            "model": upstream_model,
            "input": _build_seedance_input_items(body, prompt),
        }
        # 映射参数
        if _video_param(body, params, "resolution"):
            result["resolution"] = _video_param(body, params, "resolution")
        elif params.get("size"):
            # "1280*720" → resolution "720p"
            size = str(params["size"])
            if "1920" in size or "1080" in size:
                result["resolution"] = "1080p"
            elif "1280" in size or "720" in size:
                result["resolution"] = "720p"
            else:
                result["resolution"] = "480p"
        if _video_param(body, params, "duration") is not None:
            result["duration"] = _video_param(body, params, "duration")
        # seedance 特有参数
        result["generate_audio"] = _video_param(body, params, "generate_audio", True)
        result["watermark"] = True
        ratio = _video_param(body, params, "ratio")
        if ratio:
            result["ratio"] = ratio
        for key in ("seed", "callback_url", "return_last_frame", "execution_expires_after"):
            value = _video_param(body, params, key)
            if value not in (None, ""):
                result[key] = value
        tools = body.get("tools") or params.get("tools")
        if tools:
            result["tools"] = tools
        return result

    # ── wan 系列 ──
    if "wan" in n:
        wan_input = {"prompt": prompt}
        wan_params = dict(params or {})
        for key in ("audio_url", "negative_prompt"):
            value = None
            if isinstance(raw_input, dict):
                value = raw_input.get(key)
            if value in (None, ""):
                value = body.get(key)
            if value in (None, ""):
                value = wan_params.pop(key, None)
            else:
                wan_params.pop(key, None)
            if value not in (None, ""):
                wan_input[key] = value
        result = {
            "model": upstream_model,
            "input": wan_input,
        }
        if wan_params:
            result["parameters"] = wan_params
        return result

    # ── sora 系列 ──
    if "sora" in n:
        result = {
            "model": upstream_model,
            "input": [{"type": "message", "role": "user", "content": prompt}],
        }
        if params.get("size"):
            result["size"] = params["size"]
        if params.get("duration"):
            result["duration"] = params["duration"]
        return result

    # ── kling 系列 ──
    if "kling" in n:
        result = {
            "model": upstream_model,
            "input": [{"type": "text", "text": prompt}],
        }
        if params:
            result.update(params)
        return result

    # ── 默认透传（兼容未知模型）──
    # 默认使用数组格式的 input（豆包/DMXAPI 视频模型需要）
    result = {
        "model": upstream_model,
        "input": [{"type": "text", "text": prompt}],
    }
    if params:
        result.update(params)
    return result


def _extract_url_value(value) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return str(value.get("url") or "").strip()
    return ""


def _iter_url_values(value):
    if value is None:
        return
    if isinstance(value, str):
        for line in re.split(r"[\n,]+", value):
            cleaned = line.strip()
            if cleaned:
                yield cleaned
        return
    if isinstance(value, dict):
        url = _extract_url_value(value)
        if url:
            yield url
        return
    if isinstance(value, list):
        for item in value:
            yield from _iter_url_values(item)


def _append_seedance_media_item(items: list[dict], media_type: str, url: str, role: str | None = None) -> None:
    cleaned = str(url or "").strip()
    if not cleaned:
        return
    if media_type == "image_url":
        items.append({
            "type": "image_url",
            "image_url": {"url": cleaned},
            "role": role or "reference_image",
        })
    elif media_type == "video_url":
        items.append({
            "type": "video_url",
            "video_url": {"url": cleaned},
            "role": role or "reference_video",
        })
    elif media_type == "audio_url":
        items.append({
            "type": "audio_url",
            "audio_url": {"url": cleaned},
            "role": role or "reference_audio",
        })


def _append_seedance_input_item(items: list[dict], item: dict) -> None:
    item_type = str(item.get("type") or "").strip()
    if item_type == "text":
        text = str(item.get("text") or "").strip()
        if text:
            items.append({"type": "text", "text": text})
        return

    if item_type in {"image_url", "reference_image", "image"}:
        _append_seedance_media_item(
            items,
            "image_url",
            _extract_url_value(item.get("image_url") or item.get("url")),
            item.get("role") or "reference_image",
        )
        return

    if item_type in {"video_url", "reference_video", "video"}:
        _append_seedance_media_item(
            items,
            "video_url",
            _extract_url_value(item.get("video_url") or item.get("url")),
            item.get("role") or "reference_video",
        )
        return

    if item_type in {"audio_url", "reference_audio", "audio"}:
        _append_seedance_media_item(
            items,
            "audio_url",
            _extract_url_value(item.get("audio_url") or item.get("url")),
            item.get("role") or "reference_audio",
        )


def _build_seedance_input_items(body: dict, prompt: str) -> list[dict]:
    raw_input = body.get("input", "")
    items: list[dict] = []

    if isinstance(raw_input, list):
        for item in raw_input:
            if isinstance(item, str):
                text = item.strip()
                if text:
                    items.append({"type": "text", "text": text})
            elif isinstance(item, dict):
                _append_seedance_input_item(items, item)
    elif isinstance(raw_input, dict):
        text = prompt.strip()
        if text:
            items.append({"type": "text", "text": text})
        for url in _iter_url_values(raw_input.get("reference_images")):
            _append_seedance_media_item(items, "image_url", url)
        for url in _iter_url_values(raw_input.get("reference_videos")):
            _append_seedance_media_item(items, "video_url", url)
        for url in _iter_url_values(raw_input.get("reference_audios") or raw_input.get("reference_audio")):
            _append_seedance_media_item(items, "audio_url", url)
    else:
        text = prompt.strip()
        if text:
            items.append({"type": "text", "text": text})

    # 兼容调用方把素材放到顶层或 parameters 内的写法。
    params = body.get("parameters", {}) or {}
    for source in (body, params):
        if not isinstance(source, dict):
            continue
        for url in _iter_url_values(source.get("reference_images")):
            _append_seedance_media_item(items, "image_url", url)
        for url in _iter_url_values(source.get("reference_videos")):
            _append_seedance_media_item(items, "video_url", url)
        for url in _iter_url_values(source.get("reference_audios") or source.get("reference_audio")):
            _append_seedance_media_item(items, "audio_url", url)

    if not any(item.get("type") == "text" for item in items):
        items.insert(0, {"type": "text", "text": prompt})
    return items


def _extract_video_prompt(raw_input) -> str:
    if isinstance(raw_input, dict):
        return str(raw_input.get("prompt", "") or raw_input.get("text", "") or raw_input.get("content", ""))
    if isinstance(raw_input, str):
        return raw_input
    if isinstance(raw_input, list):
        for item in raw_input:
            if isinstance(item, str):
                return item
            if isinstance(item, dict):
                if item.get("type") == "text" and item.get("text"):
                    return str(item["text"])
                if item.get("prompt"):
                    return str(item["prompt"])
                if item.get("text"):
                    return str(item["text"])
                if item.get("content"):
                    return str(item["content"])
        return ""
    return str(raw_input)


def _video_param(body: dict, params: dict, key: str, default=None):
    if key in body:
        return body.get(key)
    if key in params:
        return params.get(key)
    return default


def _is_seedance_20_model(model_name: str) -> bool:
    n = str(model_name or "").lower()
    return "seedance" in n and ("2-0" in n or "2.0" in n)


def _seedance_duration_range(model_name: str) -> tuple[int, int]:
    if _is_seedance_20_model(model_name):
        return 4, 15
    return 4, 12


def _is_local_file_media_url(value: str | None) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    if text.lower().startswith("file://"):
        return True
    if text.startswith(("~/", "/Users/", "/home/", "/var/", "/tmp/")):
        return True
    return bool(re.match(r"^[A-Za-z]:[\\/]", text))


def _is_http_media_url(value: str | None) -> bool:
    return str(value or "").strip().lower().startswith(("http://", "https://"))


def _iter_media_urls(raw_input):
    if isinstance(raw_input, dict):
        for key in ("source_video", "video_url", "image_url", "url"):
            value = raw_input.get(key)
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict) and value.get("url"):
                yield value.get("url")
        for key in ("reference_images", "reference_videos", "media"):
            for item in raw_input.get(key) or []:
                yield from _iter_media_urls(item)
        return

    if not isinstance(raw_input, list):
        return

    for item in raw_input:
        if not isinstance(item, dict):
            continue
        for key in ("image_url", "video_url", "audio_url"):
            value = item.get(key)
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict) and value.get("url"):
                yield value.get("url")
        for media in item.get("media") or []:
            if isinstance(media, dict) and media.get("url"):
                yield media.get("url")


def _validate_no_local_file_media_urls(raw_input) -> None:
    if any(_is_local_file_media_url(url) for url in _iter_media_urls(raw_input)):
        raise HTTPException(
            400,
            "本地 file:// 或磁盘路径无法提交给上游视频模型，请填写公网可访问 URL",
        )


def _iter_seedance_reference_urls(body: dict, params: dict):
    yield from _iter_media_urls(body.get("input", ""))
    for source in (body, params):
        if not isinstance(source, dict):
            continue
        for key in ("reference_images", "reference_videos", "reference_audios", "reference_audio"):
            yield from _iter_url_values(source.get(key))


def _validate_video_submit(body: dict, upstream_model: str) -> None:
    n = str(upstream_model or "").lower()
    params = body.get("parameters", {}) or {}
    raw_input = body.get("input", "")
    _validate_no_local_file_media_urls(raw_input)
    raw_duration = _video_param(body, params, "duration")

    if "seedance" not in n:
        return
    for url in _iter_seedance_reference_urls(body, params):
        if url and not _is_http_media_url(url):
            raise HTTPException(400, "Seedance 参考图片/视频/音频需要使用 http/https 公网 URL")
    if raw_duration in (None, ""):
        return

    try:
        duration = int(float(raw_duration))
    except (TypeError, ValueError) as exc:
        min_duration, max_duration = _seedance_duration_range(upstream_model)
        raise HTTPException(400, f"当前 Seedance 模型要求 duration 为 {min_duration}-{max_duration} 之间的整数秒数") from exc

    resolution = str(_video_param(body, params, "resolution", "") or "").strip().lower()
    if resolution == "1080p" and "fast" in n and _is_seedance_20_model(upstream_model):
        raise HTTPException(400, "Seedance 2.0 Fast 不支持 1080p，请选择 480p 或 720p")

    if duration == -1:
        return

    min_duration, max_duration = _seedance_duration_range(upstream_model)
    if duration < min_duration or duration > max_duration:
        raise HTTPException(400, f"当前 Seedance 模型仅支持 {min_duration}-{max_duration} 秒视频")


def _extract_upstream_error_detail(resp) -> str:
    detail = ""
    try:
        payload = resp.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                detail = str(
                    error.get("message")
                    or error.get("detail")
                    or error.get("code")
                    or ""
                ).strip()
            if not detail:
                detail = str(payload.get("detail") or payload.get("message") or "").strip()
    except Exception:
        detail = ""

    if not detail:
        detail = (resp.text or "").strip()
    detail = detail[:500]
    if detail:
        return detail
    return f"HTTP {resp.status_code}"


def _base_model_for_get(model_name: str) -> str:
    """从 -get 模型名推断基础模型：wan2.6-get → wan2.6-t2v"""
    # 通用 -get 后缀：wan2.6-get 是通用查询模型，不对应特定基础模型
    # 直接返回去掉 -get 的名称让路由器查找
    return model_name.replace("-get", "")


async def _video_request_timeout_seconds(channel, mode: str, *, db: AsyncSession | None = None) -> float:
    """HTTP 调用超时只保护一次提交/查询请求，不代表媒体生成总等待时间。"""
    settings = get_settings()
    configured = float(getattr(channel, "timeout_seconds", 0) or 0)
    if mode == "submit":
        runtime_timeout = await get_runtime_float_config(
            "media_submit_http_timeout_seconds",
            float(settings.MEDIA_SUBMIT_HTTP_TIMEOUT_SECONDS or 30.0),
            db=db,
            min_value=1.0,
        )
        return max(configured, runtime_timeout)
    if mode == "query":
        runtime_timeout = await get_runtime_float_config(
            "media_query_http_timeout_seconds",
            float(settings.MEDIA_QUERY_HTTP_TIMEOUT_SECONDS or 30.0),
            db=db,
            min_value=1.0,
        )
        return max(configured, runtime_timeout)
    return max(configured, 30.0)


def _extract_json_text_payload(data: dict) -> dict | None:
    output = data.get("output") if isinstance(data, dict) else None
    if not isinstance(output, list):
        return None
    for item in output:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            text = part.get("text")
            if not text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    return None


def _extract_media_upload_result(data: dict, media_kind: str) -> dict:
    payload = _extract_json_text_payload(data) or data
    resp = payload.get("Resp") or payload.get("resp") or payload
    if not isinstance(resp, dict):
        resp = {}

    if media_kind == "image":
        url = (
            resp.get("img_url")
            or resp.get("image_url")
            or resp.get("url")
            or payload.get("img_url")
            or payload.get("image_url")
            or payload.get("url")
        )
        media_id = resp.get("img_id") or resp.get("media_id") or payload.get("img_id")
    else:
        url = resp.get("url") or resp.get("video_url") or payload.get("url") or payload.get("video_url")
        media_id = resp.get("media_id") or payload.get("media_id")

    return {
        "url": str(url or "").strip(),
        "media_id": str(media_id or "").strip(),
        "raw": payload,
    }


def _media_upload_kind(content_type: str, requested_kind: str | None) -> str:
    kind = str(requested_kind or "").strip().lower()
    if kind in {"image", "video"}:
        return kind
    if content_type.startswith("image/"):
        return "image"
    if content_type.startswith("video/"):
        return "video"
    return ""


def _playground_media_dir() -> Path:
    settings = get_settings()
    configured = Path(settings.PLAYGROUND_MEDIA_DIR or "storage/playground-media")
    if not configured.is_absolute():
        configured = _PROJECT_ROOT / configured
    configured.mkdir(parents=True, exist_ok=True)
    return configured


def _safe_media_extension(filename: str | None, content_type: str, media_kind: str) -> str:
    allowed = _IMAGE_EXTENSIONS if media_kind == "image" else _VIDEO_EXTENSIONS
    ext = Path(filename or "").suffix.lower()
    if ext in allowed:
        return ext
    guessed = (mimetypes.guess_extension(content_type) or "").lower()
    if guessed in allowed:
        return guessed
    return ".png" if media_kind == "image" else ".mp4"


def _public_base_url(request: Request) -> str:
    configured = (get_settings().PUBLIC_BASE_URL or "").strip().rstrip("/")
    request_host = (
        request.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip()
        or request.headers.get("Host", "").strip()
        or request.url.netloc
    )
    request_hostname = (urlsplit(f"//{request_host}").hostname or "").strip().lower()
    configured_hostname = (urlsplit(configured).hostname or "").strip().lower() if configured else ""

    # 本地调试时，文件实际保存在本地 API 容器。如果强行返回线上域名，
    # URL 会指向另一台服务器，导致“上传的图片”和“输入框里的地址”不是同一份文件。
    if configured and not (
        _is_loopback_hostname(request_hostname)
        and configured_hostname
        and configured_hostname != request_hostname
    ):
        return configured

    forwarded_proto = request.headers.get("X-Forwarded-Proto", "").split(",", 1)[0].strip()
    scheme = forwarded_proto or request.url.scheme
    host = request_host or request.url.netloc
    return f"{scheme}://{host}".rstrip("/")


def _absolute_public_media_url(request: Request, filename: str) -> str:
    return f"{_public_base_url(request)}{_PLAYGROUND_MEDIA_PUBLIC_PATH}/{filename}"


def _request_hostname(request: Request) -> str:
    request_host = (
        request.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip()
        or request.headers.get("Host", "").strip()
        or request.url.netloc
    )
    return (urlsplit(f"//{request_host}").hostname or "").strip().lower()


def _is_loopback_hostname(hostname: str) -> bool:
    host = (hostname or "").strip().lower()
    if host in {"localhost", "0.0.0.0"}:
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_unspecified
    except ValueError:
        return False


def _has_local_external_base_mismatch(request: Request) -> bool:
    configured = (get_settings().PUBLIC_BASE_URL or "").strip().rstrip("/")
    if not configured:
        return False
    configured_hostname = (urlsplit(configured).hostname or "").strip().lower()
    request_hostname = _request_hostname(request)
    return bool(
        configured_hostname
        and configured_hostname != request_hostname
        and _is_loopback_hostname(request_hostname)
    )


def _is_publicly_reachable_url(url: str) -> bool:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "0.0.0.0"} or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified)
    except ValueError:
        return "." in host


@router.get("/responses/media/{filename}", include_in_schema=False)
async def serve_response_media(filename: str):
    if "/" in filename or "\\" in filename or filename.startswith("."):
        raise HTTPException(400, "非法素材路径")
    path = _playground_media_dir() / filename
    if not path.is_file():
        raise HTTPException(404, "素材不存在")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "public, max-age=604800"})


@router.post("/responses/media-upload")
async def upload_response_media(
    request: Request,
    model: str = Form(...),
    kind: str | None = Form(None),
    file: UploadFile = File(...),
    _api_key: ApiKey = Depends(authenticate_api_key),
):
    """Upload local Playground media and return a platform-hosted public URL."""
    if not model:
        raise HTTPException(400, "缺少 model 参数")

    guessed_content_type = (mimetypes.guess_type(file.filename or "")[0] or "").lower()
    raw_content_type = (file.content_type or "").lower()
    content_type = raw_content_type
    if not content_type or content_type == "application/octet-stream":
        content_type = guessed_content_type or "application/octet-stream"
    media_kind = _media_upload_kind(content_type, kind)
    if not media_kind:
        raise HTTPException(415, "仅支持上传图片或视频素材")

    content = await file.read()
    if not content:
        raise HTTPException(400, "上传文件为空")

    max_bytes = _MEDIA_UPLOAD_IMAGE_MAX_BYTES if media_kind == "image" else _MEDIA_UPLOAD_VIDEO_MAX_BYTES
    if len(content) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(413, f"本地{ '图片' if media_kind == 'image' else '视频' }不能超过 {limit_mb}MB")

    if media_kind == "image" and not content_type.startswith("image/"):
        raise HTTPException(415, "图片上传仅支持图片文件")
    if media_kind == "video" and not content_type.startswith("video/"):
        raise HTTPException(415, "视频上传仅支持视频文件")

    ext = _safe_media_extension(file.filename, content_type, media_kind)
    stored_filename = f"{media_kind}_{uuid.uuid4().hex}{ext}"
    target = _playground_media_dir() / stored_filename
    target.write_bytes(content)

    public_url = _absolute_public_media_url(request, stored_filename)
    warning = ""
    if _has_local_external_base_mismatch(request):
        warning = "当前页面通过 localhost 访问，素材只保存在本地服务。请使用上游可访问的素材地址，或通过已部署的网关访问测试广场。"
    elif not _is_publicly_reachable_url(public_url):
        warning = "当前站点地址看起来不是公网地址；请配置 PUBLIC_BASE_URL 为可被上游访问的域名，否则模型可能无法读取素材"

    return {
        "kind": media_kind,
        "url": public_url,
        "source": "platform_public_url",
        "filename": file.filename,
        "stored_filename": stored_filename,
        "content_type": content_type,
        "size_bytes": len(content),
        "publicly_reachable": _is_publicly_reachable_url(public_url),
        **({"warning": warning} if warning else {}),
    }


def _extract_json_text_payload(data: dict) -> dict | None:
    output = data.get("output") if isinstance(data, dict) else None
    if not isinstance(output, list):
        return None
    for item in output:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            text = part.get("text")
            if not text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    return None


def _extract_media_upload_result(data: dict, media_kind: str) -> dict:
    payload = _extract_json_text_payload(data) or data
    resp = payload.get("Resp") or payload.get("resp") or payload
    if not isinstance(resp, dict):
        resp = {}

    if media_kind == "image":
        url = (
            resp.get("img_url")
            or resp.get("image_url")
            or resp.get("url")
            or payload.get("img_url")
            or payload.get("image_url")
            or payload.get("url")
        )
        media_id = resp.get("img_id") or resp.get("media_id") or payload.get("img_id")
    else:
        url = resp.get("url") or resp.get("video_url") or payload.get("url") or payload.get("video_url")
        media_id = resp.get("media_id") or payload.get("media_id")

    return {
        "url": str(url or "").strip(),
        "media_id": str(media_id or "").strip(),
        "raw": payload,
    }


def _media_upload_kind(content_type: str, requested_kind: str | None) -> str:
    kind = str(requested_kind or "").strip().lower()
    if kind in {"image", "video"}:
        return kind
    if content_type.startswith("image/"):
        return "image"
    if content_type.startswith("video/"):
        return "video"
    return ""


def _playground_media_dir() -> Path:
    settings = get_settings()
    configured = Path(settings.PLAYGROUND_MEDIA_DIR or "storage/playground-media")
    if not configured.is_absolute():
        configured = _PROJECT_ROOT / configured
    configured.mkdir(parents=True, exist_ok=True)
    return configured


def _safe_media_extension(filename: str | None, content_type: str, media_kind: str) -> str:
    allowed = _IMAGE_EXTENSIONS if media_kind == "image" else _VIDEO_EXTENSIONS
    ext = Path(filename or "").suffix.lower()
    if ext in allowed:
        return ext
    guessed = (mimetypes.guess_extension(content_type) or "").lower()
    if guessed in allowed:
        return guessed
    return ".png" if media_kind == "image" else ".mp4"


def _public_base_url(request: Request) -> str:
    configured = (get_settings().PUBLIC_BASE_URL or "").strip().rstrip("/")
    request_host = (
        request.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip()
        or request.headers.get("Host", "").strip()
        or request.url.netloc
    )
    request_hostname = (urlsplit(f"//{request_host}").hostname or "").strip().lower()
    configured_hostname = (urlsplit(configured).hostname or "").strip().lower() if configured else ""

    # 本地调试时，文件实际保存在本地 API 容器。如果强行返回线上域名，
    # URL 会指向另一台服务器，导致“上传的图片”和“输入框里的地址”不是同一份文件。
    if configured and not (
        _is_loopback_hostname(request_hostname)
        and configured_hostname
        and configured_hostname != request_hostname
    ):
        return configured

    forwarded_proto = request.headers.get("X-Forwarded-Proto", "").split(",", 1)[0].strip()
    scheme = forwarded_proto or request.url.scheme
    host = request_host or request.url.netloc
    return f"{scheme}://{host}".rstrip("/")


def _absolute_public_media_url(request: Request, filename: str) -> str:
    return f"{_public_base_url(request)}{_PLAYGROUND_MEDIA_PUBLIC_PATH}/{filename}"


def _request_hostname(request: Request) -> str:
    request_host = (
        request.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip()
        or request.headers.get("Host", "").strip()
        or request.url.netloc
    )
    return (urlsplit(f"//{request_host}").hostname or "").strip().lower()


def _is_loopback_hostname(hostname: str) -> bool:
    host = (hostname or "").strip().lower()
    if host in {"localhost", "0.0.0.0"}:
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_unspecified
    except ValueError:
        return False


def _has_local_external_base_mismatch(request: Request) -> bool:
    configured = (get_settings().PUBLIC_BASE_URL or "").strip().rstrip("/")
    if not configured:
        return False
    configured_hostname = (urlsplit(configured).hostname or "").strip().lower()
    request_hostname = _request_hostname(request)
    return bool(
        configured_hostname
        and configured_hostname != request_hostname
        and _is_loopback_hostname(request_hostname)
    )


def _is_publicly_reachable_url(url: str) -> bool:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "0.0.0.0"} or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified)
    except ValueError:
        return "." in host


@router.get("/responses/media/{filename}", include_in_schema=False)
async def serve_response_media(filename: str):
    if "/" in filename or "\\" in filename or filename.startswith("."):
        raise HTTPException(400, "非法素材路径")
    path = _playground_media_dir() / filename
    if not path.is_file():
        raise HTTPException(404, "素材不存在")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "public, max-age=604800"})


@router.post("/responses/media-upload")
async def upload_response_media(
    request: Request,
    model: str = Form(...),
    kind: str | None = Form(None),
    file: UploadFile = File(...),
    _api_key: ApiKey = Depends(authenticate_api_key),
):
    """Upload local Playground media and return a platform-hosted public URL."""
    if not model:
        raise HTTPException(400, "缺少 model 参数")

    guessed_content_type = (mimetypes.guess_type(file.filename or "")[0] or "").lower()
    raw_content_type = (file.content_type or "").lower()
    content_type = raw_content_type
    if not content_type or content_type == "application/octet-stream":
        content_type = guessed_content_type or "application/octet-stream"
    media_kind = _media_upload_kind(content_type, kind)
    if not media_kind:
        raise HTTPException(415, "仅支持上传图片或视频素材")

    content = await file.read()
    if not content:
        raise HTTPException(400, "上传文件为空")

    max_bytes = _MEDIA_UPLOAD_IMAGE_MAX_BYTES if media_kind == "image" else _MEDIA_UPLOAD_VIDEO_MAX_BYTES
    if len(content) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(413, f"本地{ '图片' if media_kind == 'image' else '视频' }不能超过 {limit_mb}MB")

    if media_kind == "image" and not content_type.startswith("image/"):
        raise HTTPException(415, "图片上传仅支持图片文件")
    if media_kind == "video" and not content_type.startswith("video/"):
        raise HTTPException(415, "视频上传仅支持视频文件")

    ext = _safe_media_extension(file.filename, content_type, media_kind)
    stored_filename = f"{media_kind}_{uuid.uuid4().hex}{ext}"
    target = _playground_media_dir() / stored_filename
    target.write_bytes(content)

    public_url = _absolute_public_media_url(request, stored_filename)
    warning = ""
    if _has_local_external_base_mismatch(request):
        warning = "当前页面通过 localhost 访问，素材只保存在本地服务。请使用上游可访问的素材地址，或通过已部署的网关访问测试广场。"
    elif not _is_publicly_reachable_url(public_url):
        warning = "当前站点地址看起来不是公网地址；请配置 PUBLIC_BASE_URL 为可被上游访问的域名，否则模型可能无法读取素材"

    return {
        "kind": media_kind,
        "url": public_url,
        "source": "platform_public_url",
        "filename": file.filename,
        "stored_filename": stored_filename,
        "content_type": content_type,
        "size_bytes": len(content),
        "publicly_reachable": _is_publicly_reachable_url(public_url),
        **({"warning": warning} if warning else {}),
    }


def _normalize_seedance_video_url(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = (
        value.strip()
        .strip('\'"')
        .replace("\\/", "/")
        .replace("\\u0026", "&")
        .replace("\\u003d", "=")
        .replace("\\u003f", "?")
    )
    for separator in ("\\n", "\\r", "\n", "\r", '","', '"}', '"]', " 时长:", "\\t"):
        if separator in cleaned:
            cleaned = cleaned.split(separator, 1)[0]
    return cleaned.rstrip(",")


def _extract_seedance_video_url(resp_text: str) -> str | None:
    import re

    def walk(value) -> str | None:
        if isinstance(value, dict):
            for key in ("video_url", "url"):
                candidate = _normalize_seedance_video_url(value.get(key))
                if candidate:
                    return candidate
            for nested in value.values():
                candidate = walk(nested)
                if candidate:
                    return candidate
        elif isinstance(value, list):
            for nested in value:
                candidate = walk(nested)
                if candidate:
                    return candidate
        elif isinstance(value, str):
            text = value.strip()
            if text.startswith("{") or text.startswith("["):
                try:
                    candidate = walk(json.loads(text))
                    if candidate:
                        return candidate
                except json.JSONDecodeError:
                    pass
        return None

    try:
        candidate = walk(json.loads(resp_text))
        if candidate:
            return candidate
    except json.JSONDecodeError:
        pass

    url_match = re.search(r'视频URL:\s*(https?://\S+)', resp_text)
    if url_match:
        candidate = _normalize_seedance_video_url(url_match.group(1))
        if candidate:
            return candidate

    try:
        for line in resp_text.split('\n'):
            line = line.strip()
            if line.startswith('data:'):
                line = line[5:].strip()
            if line and line != '[DONE]':
                try:
                    data = json.loads(line)
                    candidate = _normalize_seedance_video_url(data.get('video_url') or data.get('url'))
                    if candidate:
                        return candidate
                except json.JSONDecodeError:
                    continue
    except Exception:
        pass

    url_match = re.search(r'["\']video_url["\']\s*:\s*["\']([^"\']+)["\']', resp_text)
    if url_match:
        candidate = _normalize_seedance_video_url(url_match.group(1))
        if candidate:
            return candidate

    for candidate in re.findall(r'https?://[^\s"\'<>]+', resp_text):
        cleaned = _normalize_seedance_video_url(candidate)
        if cleaned and any(token in cleaned.lower() for token in ['.mp4', '.mov', 'video', 'seedance']):
            return cleaned

    return None


# ── Chat 模型：Responses ↔ Chat Completions 转换 ──

def _responses_to_chat_body(body: dict) -> dict:
    """将 Responses API 请求转为 Chat Completions 格式"""
    messages = []

    if body.get("instructions"):
        messages.append({"role": "system", "content": body["instructions"]})

    input_data = body.get("input", "")
    if isinstance(input_data, str):
        messages.append({"role": "user", "content": input_data})
    elif isinstance(input_data, list):
        for item in input_data:
            if isinstance(item, str):
                messages.append({"role": "user", "content": item})
            elif isinstance(item, dict):
                messages.append(item)

    chat_body = {"model": body.get("model"), "messages": messages}

    if body.get("temperature") is not None:
        chat_body["temperature"] = body["temperature"]
    if body.get("max_output_tokens"):
        chat_body["max_tokens"] = body["max_output_tokens"]
    if body.get("top_p") is not None:
        chat_body["top_p"] = body["top_p"]
    if body.get("stream"):
        chat_body["stream"] = True
    if body.get("tools"):
        chat_body["tools"] = body["tools"]

    return chat_body


def _chat_response_to_responses(chat_result: dict, response_id: str) -> dict:
    """将 Chat Completions 响应转为 Responses API 格式"""
    choices = chat_result.get("choices", [])
    output = []

    for choice in choices:
        msg = choice.get("message", {})
        content = msg.get("content", "")
        if content:
            output.append({
                "type": "message",
                "id": f"msg_{uuid.uuid4().hex[:24]}",
                "status": "completed",
                "role": "assistant",
                "content": [{"type": "output_text", "text": content}],
            })
        tool_calls = msg.get("tool_calls", [])
        for tc in tool_calls:
            output.append({
                "type": "function_call",
                "id": tc.get("id", f"fc_{uuid.uuid4().hex[:12]}"),
                "call_id": tc.get("id", ""),
                "name": tc.get("function", {}).get("name", ""),
                "arguments": tc.get("function", {}).get("arguments", ""),
                "status": "completed",
            })

    usage = chat_result.get("usage", {})
    return {
        "id": response_id,
        "object": "response",
        "created_at": chat_result.get("created", int(time.time())),
        "status": "completed",
        "model": chat_result.get("model", ""),
        "output": output,
        "usage": {
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0),
        },
    }


# ── 主路由 ──

@router.post("/responses")
async def create_response(
    request: Request,
    response: Response,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """OpenAI Responses API — 支持 Chat 模型和视频模型"""
    body = await request.json()
    model_name = body.get("model")
    is_stream = body.get("stream", False)
    request_id = normalize_request_id(getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id"))
    response.headers["X-Request-Id"] = request_id

    if not model_name:
        raise HTTPException(400, "缺少 model 参数")

    # 组织模型可见性检查
    await ensure_model_visible(api_key, model_name)

    # 限流
    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit)
    if not allowed:
        raise HTTPException(429, "请求过于频繁")

    # 检测 -get 查询
    if _is_get_query(model_name):
        return await _handle_video_query(request, body, api_key, db, model_name)

    # 查询 PublishedModel 获取分类
    pm_result = await db.execute(
        select(PublishedModel)
        .where(PublishedModel.model_id == model_name)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
            .selectinload(Channel.models)
        )
    )
    pm = pm_result.scalar_one_or_none()
    category = pm.category if pm else None
    if pm:
        # 对外模型按自己的契约接收请求，渠道只在内部被选路。Vidu 等原生能力
        # 可以直接使用 prompt/images/duration 等字段；旧 input/parameters 请求
        # 仍会被保留以兼容已经接入的调用方。
        body = normalize_public_request(body, pm)
    contract_profile = contract_profile_for_model(pm) if pm else ""

    # 同步图片模型不应该被当成 Responses 聊天请求兜底，否则会误发到
    # 上游 chat/completions。用户应按公开文档调用 /v1/images/generations。
    if _is_sync_image_model(category, contract_profile):
        raise HTTPException(
            400,
            f"图片模型 {model_name} 请调用 /v1/images/generations；/v1/responses 仅用于已声明的异步媒体任务。",
        )

    # 视频和已声明的长耗时图片模型都走异步任务。
    if _is_video_model(model_name, category) or is_async_media_profile(contract_profile):
        existing_task = await _existing_media_task_for_request(db, api_key=api_key, request_id=request_id)
        if existing_task:
            existing_channel = await _task_channel_for_super_admin(db, api_key=api_key, task=existing_task)
            return _media_task_submit_response(existing_task, api_key=api_key, channel=existing_channel)

        media_limit = await get_media_generation_limit()
        media_allowed, scope_label = await check_media_rate_limit(api_key, media_limit)
        if not media_allowed:
            raise HTTPException(
                429,
                f"{scope_label or '当前用户'}图片/视频生成并发限制已达上限，每分钟最多 {media_limit} 次",
            )
        capacity_allowed, capacity_reason = await check_media_task_capacity(db, api_key)
        if not capacity_allowed:
            raise HTTPException(429, capacity_reason or "媒体任务并发已达上限，请稍后再试")
        return await _handle_video_submit(body, api_key, db, model_name, request_id)

    # Chat 模型走原有逻辑
    chat_body = _responses_to_chat_body(body)
    response_id = f"resp_{uuid.uuid4().hex[:24]}"

    result = await ChannelRouter.select_channel(db, model_name)
    if not result:
        await mark_model_all_channels_unavailable(db, model_name, "无可用渠道")
        raise HTTPException(502, model_recheck_guidance(model_name, "无可用渠道"))

    channel, channel_model = result
    provider = get_provider(channel, channel_model)
    apply_sku_fixed_parameters(chat_body, channel_model)

    try:
        if is_stream:
            return await _handle_stream(provider, chat_body, response_id, channel_model)
        chat_result = await provider.chat_completions(chat_body)
        if not has_non_empty_chat_output(chat_result):
            await mark_model_runtime_unavailable(db, channel_model.model_name, "响应内容为空")
            raise HTTPException(502, "响应内容为空")
        await mark_model_runtime_available(db, channel_model.model_name)
        await ChannelRouter.report_success(db, channel)
        return _chat_response_to_responses(chat_result, response_id)
    except HTTPException:
        raise
    except Exception as e:
        public_error = concise_model_error(e)
        await mark_model_runtime_unavailable(db, channel_model.model_name, public_error)
        await ChannelRouter.report_failure(db, channel)
        raise HTTPException(502, f"模型调用失败：{public_error}")


# ── 视频模型：提交任务 ──

def _estimated_media_seconds(body: dict) -> int:
    try:
        params = body.get("parameters", {}) or {}
        return int(float(_video_param(body, params, "duration", 0) or 0))
    except (TypeError, ValueError):
        return 0


def _parse_media_submit_time(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(TZ_SHANGHAI).replace(tzinfo=None)
    return parsed


def _media_submit_lease_active(metadata: dict, current_time: datetime | None = None) -> bool:
    if str(metadata.get("phase") or "") != "submitting":
        return False
    submitted_at = _parse_media_submit_time(metadata.get("submitted_to_worker_at"))
    if not submitted_at:
        return False
    current_time = current_time or now_shanghai()
    return current_time - submitted_at < timedelta(seconds=_MEDIA_SUBMIT_LEASE_SECONDS)


def _media_task_idempotency_key(api_key: ApiKey, request_id: str) -> str:
    return f"responses-media:{api_key.id}:{request_id}"[:100]


def _media_task_submit_response(
    task: AsyncTask,
    *,
    api_key: ApiKey,
    channel: Channel | None = None,
) -> dict:
    payload = {
        "id": task.id,
        "object": "response",
        "status": task.status or "pending",
        "model": task.model_name or task.action,
        "task_id": task.id,
    }
    return attach_actual_channel_name(payload, api_key=api_key, channel=channel)


async def _existing_media_task_for_request(
    db: AsyncSession,
    *,
    api_key: ApiKey,
    request_id: str,
) -> AsyncTask | None:
    result = await db.execute(
        select(AsyncTask).where(
            AsyncTask.idempotency_key == _media_task_idempotency_key(api_key, request_id),
            AsyncTask.api_key_id == api_key.id,
            AsyncTask.task_type.in_(("video", "image")),
        )
    )
    return result.scalar_one_or_none()


def _extract_upstream_task_id(upstream_data: dict) -> str | None:
    if not isinstance(upstream_data, dict):
        return None

    # 格式1: 部分媒体渠道直接返回顶层任务 ID。
    if upstream_data.get("task_id"):
        return str(upstream_data["task_id"])
    if upstream_data.get("id") and not upstream_data.get("output"):
        return str(upstream_data["id"])

    # 格式2: wan 返回 {"output": [{"content": [{"text": "{\"task_id\":\"xxx\"}"}]}]}
    output = upstream_data.get("output", [])
    if output and isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content", [])
            for c in content:
                if not isinstance(c, dict):
                    continue
                text = c.get("text", "")
                if text:
                    try:
                        parsed = json.loads(text)
                    except json.JSONDecodeError:
                        continue
                    if parsed.get("task_id"):
                        return str(parsed["task_id"])

    # 格式3: 直接有 request_id
    if upstream_data.get("request_id"):
        return str(upstream_data["request_id"])
    return None


def _extract_direct_response_image_url(upstream_data: dict) -> str | None:
    """从 DMX Responses 图像直返结果中提取图片 URL。"""
    if not isinstance(upstream_data, dict):
        return None

    def from_payload(payload: object) -> str | None:
        if isinstance(payload, dict):
            for key in ("image_url", "img_url", "url"):
                value = payload.get(key)
                if value:
                    return str(value).strip()
            for value in payload.values():
                nested = from_payload(value)
                if nested:
                    return nested
        elif isinstance(payload, list):
            for item in payload:
                nested = from_payload(item)
                if nested:
                    return nested
        return None

    for item in upstream_data.get("output", []) or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content", []) or []:
            if not isinstance(part, dict):
                continue
            text = str(part.get("text") or "").strip()
            if not text:
                continue
            if part.get("type") == "image" and text.startswith(("http://", "https://")):
                return text
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None
            nested = from_payload(parsed)
            if nested:
                return nested
            markdown_match = re.search(r"!\[[^\]]*]\((https?://[^)\s]+)\)", text)
            if markdown_match:
                return markdown_match.group(1).strip()
            url_match = re.search(r"https?://[^\s)\"'<>]+", text)
            if url_match:
                return url_match.group(0).strip()

    return from_payload(upstream_data)


def _media_task_success_result_data(task: AsyncTask, result_data: dict | None) -> dict:
    data = dict(result_data or {})
    previous = task.result_data if isinstance(task.result_data, dict) else {}
    for key in (
        "storage_policy",
        "provider_binding_id",
        "upstream_model",
        "estimated_cost",
        "estimated_seconds",
        "pre_charge_amount",
        "submitted_to_worker_at",
    ):
        value = previous.get(key)
        if value is not None and key not in data:
            data[key] = value
    data["phase"] = "success"
    data.pop("submit_lease_id", None)
    return data


async def _submit_media_task_to_upstream(
    body: dict,
    channel,
    channel_model,
    *,
    model_name: str,
    request_id: str | None = None,
    db: AsyncSession | None = None,
) -> tuple[dict, str | None]:
    import httpx

    native_submission = await _submit_native_media_task(body, channel, channel_model)
    if native_submission is not None:
        upstream_data = native_submission.get("raw_response") or {}
        upstream_task_id = native_submission.get("upstream_task_id") or _extract_upstream_task_id(upstream_data)
        return upstream_data, str(upstream_task_id) if upstream_task_id else None

    upstream_model = channel_model.upstream_model
    upstream_profile = (
        getattr(channel_model, "protocol_profile_resolved", None)
        or getattr(channel_model, "protocol_profile", None)
    )
    upstream_body = _build_video_request(
        body,
        upstream_model,
        upstream_profile,
    )
    base_url = channel.base_url.rstrip("/").replace("/v1", "")
    headers = bearer_auth_headers(channel.api_key)
    submit_timeout = await _video_request_timeout_seconds(channel, "submit", db=db)
    async with httpx.AsyncClient(timeout=httpx.Timeout(submit_timeout, connect=10.0)) as client:
        resp = await client.post(
            f"{base_url}/v1/responses",
            headers=headers,
            json=upstream_body,
        )

    if resp.status_code >= 400:
        error_detail_raw = _extract_upstream_error_detail(resp)
        error_detail = concise_model_error(f"HTTP {resp.status_code}: {error_detail_raw}", "视频任务提交失败")
        logger.warning(
            "Media submit upstream rejected: model=%s upstream_model=%s status=%s request_id=%s body=%s response=%s",
            model_name,
            upstream_model,
            resp.status_code,
            request_id,
            json.dumps(upstream_body, ensure_ascii=False)[:1000],
            error_detail_raw,
        )
        client_status = resp.status_code
        if client_status >= 500 and any(token in error_detail_raw.lower() for token in ("url", "media", "素材")):
            client_status = 400
        raise HTTPException(client_status, f"上游错误：{error_detail}")

    upstream_data = resp.json()
    if upstream_profile == "dmx_responses_image":
        return upstream_data, None

    upstream_task_id = _extract_upstream_task_id(upstream_data)

    if not upstream_task_id:
        logger.warning(
            "Media submit response missing task id: model=%s upstream_model=%s profile=%s request_id=%s keys=%s response=%s",
            model_name,
            upstream_model,
            upstream_profile,
            request_id,
            sorted(upstream_data.keys()) if isinstance(upstream_data, dict) else type(upstream_data).__name__,
            json.dumps(upstream_data, ensure_ascii=False)[:3000],
        )

    return upstream_data, upstream_task_id


async def _load_media_task_route(db: AsyncSession, task: AsyncTask) -> tuple[Channel, ModelProvider] | None:
    metadata = task.result_data if isinstance(task.result_data, dict) else {}
    binding_id = metadata.get("provider_binding_id")
    if binding_id:
        binding = await db.get(
            ModelProvider,
            str(binding_id),
            options=(
                selectinload(ModelProvider.channel).selectinload(Channel.models),
                selectinload(ModelProvider.channel_model),
                selectinload(ModelProvider.published_model),
            ),
        )
        if binding and binding.is_active and binding.channel_id == task.channel_id and binding.channel:
            return binding.channel, binding

    if not task.channel_id or not task.model_name:
        return None

    result = await db.execute(
        select(ModelProvider)
        .join(PublishedModel, ModelProvider.published_model_id == PublishedModel.id)
        .where(
            ModelProvider.channel_id == task.channel_id,
            ModelProvider.is_active.is_(True),
            PublishedModel.model_id == task.model_name,
        )
        .options(
            selectinload(ModelProvider.channel).selectinload(Channel.models),
            selectinload(ModelProvider.channel_model),
            selectinload(ModelProvider.published_model),
        )
        .order_by(ModelProvider.priority.asc(), ModelProvider.created_at.asc())
        .limit(1)
    )
    binding = result.scalar_one_or_none()
    if not binding or not binding.channel:
        return None
    return binding.channel, binding


async def _handle_video_submit(body: dict, api_key: ApiKey, db: AsyncSession, model_name: str, request_id: str):
    """创建媒体异步任务并入队，真正的上游提交由 worker 处理。"""
    from app.core.billing import pre_consume, calculate_cost
    from app.core.channel_balance import evaluate_channel_balance_guard

    existing_task = await _existing_media_task_for_request(db, api_key=api_key, request_id=request_id)
    if existing_task:
        existing_channel = await _task_channel_for_super_admin(db, api_key=api_key, task=existing_task)
        return _media_task_submit_response(existing_task, api_key=api_key, channel=existing_channel)

    result = await ChannelRouter.select_channel(db, model_name)
    if not result:
        await mark_model_all_channels_unavailable(db, model_name, "无可用渠道")
        raise HTTPException(502, model_recheck_guidance(model_name, "无可用渠道"))

    channel, channel_model = result
    public_profile = contract_profile_for_model(
        getattr(channel_model, "published_model", None),
        channel_model,
    )
    media_task_type = "image" if is_async_image_profile(public_profile) else "video"
    from app.core.channel_sku import SKUParameterError, normalize_sku_request

    try:
        body = normalize_sku_request(body, channel_model)
    except SKUParameterError as exc:
        await release_concurrency(channel.id)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    upstream_model = channel_model.upstream_model
    _validate_video_submit(body, upstream_model)

    estimated_seconds = _estimated_media_seconds(body)
    estimated_cost, _ = calculate_cost(
        channel_model,
        prompt_tokens=0,
        completion_tokens=0,
        billed_requests=1,
        billed_seconds=estimated_seconds,
    )
    allowed, reason = evaluate_channel_balance_guard(
        channel,
        estimated_cost=estimated_cost,
        long_task=True,
    )
    if not allowed:
        await release_concurrency(channel.id)
        await mark_model_runtime_unavailable(db, model_name, reason)
        raise HTTPException(503, f"{channel.name} 暂不可用：{reason}")

    try:
        pre = await pre_consume(
            api_key,
            channel_model,
            estimated_requests=1,
            estimated_seconds=estimated_seconds,
            request_id=request_id,
            reason=f"视频任务预扣: {model_name}",
        )
    except Exception:
        await release_concurrency(channel.id)
        raise

    storage_policy = _playground_storage_policy(None, body) or _EXTERNAL_ONLY_STORAGE_POLICY
    task = AsyncTask(
        id=str(uuid.uuid4()),
        task_type=media_task_type,
        user_id=api_key.user_id,
        api_key_id=api_key.id,
        channel_id=channel.id,
        request_id=request_id,
        model_name=model_name,
        upstream_task_id=None,
        status="pending",
        progress=0,
        action=model_name,
        request_body=json.dumps(body, ensure_ascii=False)[:5000],
        result_data={
            "phase": "queued",
            "storage_policy": storage_policy,
            "provider_binding_id": getattr(channel_model, "id", None),
            "upstream_model": upstream_model,
            "estimated_cost": estimated_cost,
            "estimated_seconds": estimated_seconds,
            "pre_charge_amount": float(pre.get("amount") or 0.0),
        },
        cost=estimated_cost,
        charge=float(pre.get("amount") or 0.0),
        idempotency_key=_media_task_idempotency_key(api_key, request_id),
    )
    try:
        db.add(task)
        await db.flush()
    except Exception:
        from app.core.billing import refund_consumption
        try:
            await refund_consumption(
                api_key,
                float(pre.get("amount") or 0.0),
                request_id=request_id,
                reason=f"媒体任务入队失败退款: {model_name}",
            )
        finally:
            await release_concurrency(channel.id)
        raise
    await release_concurrency(channel.id)

    return _media_task_submit_response(task, api_key=api_key, channel=channel)


async def _refund_queued_media_task_precharge(
    db: AsyncSession,
    task: AsyncTask,
    api_key: ApiKey,
    *,
    reason: str,
) -> None:
    if task.refunded_at:
        return
    metadata = task.result_data if isinstance(task.result_data, dict) else {}
    amount = float(metadata.get("pre_charge_amount") or task.charge or 0.0)
    if amount <= 0:
        return
    from app.core.billing import refund_consumption
    await refund_consumption(
        api_key,
        amount,
        request_id=task.request_id,
        task_id=task.id,
        reason=reason,
    )
    task.refunded_at = now_shanghai()
    task.refund_amount = amount


async def _fail_queued_media_task(
    db: AsyncSession,
    task: AsyncTask,
    api_key: ApiKey,
    *,
    error_message: str,
    error_code: str = "submit_failed",
    detail: dict | str | None = None,
) -> None:
    metadata = dict(task.result_data or {})
    metadata["phase"] = "failed"
    metadata["submit_error_code"] = error_code
    metadata["submit_error_message"] = error_message[:500]
    metadata.pop("submit_lease_id", None)
    metadata.pop("submitted_to_worker_at", None)
    task.result_data = metadata
    task.status = "failed"
    task.error_message = error_message[:1000]
    task.completed_at = now_shanghai()
    task.last_poll_error = task.error_message
    from app.core.task_error_logs import create_task_error_log_if_missing
    await create_task_error_log_if_missing(
        db,
        task=task,
        stage="submit",
        error_message=task.error_message,
        error_code=error_code,
        detail=detail,
    )
    await _refund_queued_media_task_precharge(
        db,
        task,
        api_key,
        reason=f"媒体任务提交失败退款: {task.model_name or task.action}",
    )


async def submit_queued_media_task(db: AsyncSession, task_id: str) -> bool:
    """由 worker 提交 API 已接单的媒体任务。

    返回 True 表示该任务本轮已被处理到 running/failed；返回 False 表示
    暂时未处理（例如提交并发已满），worker 后续轮询会继续尝试。
    """
    from app.core.billing import record_usage, settle_consumption

    result = await db.execute(
        select(AsyncTask).where(
            AsyncTask.id == task_id,
            AsyncTask.task_type.in_(("video", "image")),
            AsyncTask.status.in_(("pending", "running")),
            AsyncTask.upstream_task_id.is_(None),
        ).with_for_update()
    )
    task = result.scalar_one_or_none()
    if not task:
        return False

    metadata = dict(task.result_data or {})
    if _media_submit_lease_active(metadata):
        if task.status == "pending":
            task.status = "running"
            task.progress = max(task.progress or 0, 1)
            task.started_at = task.started_at or _parse_media_submit_time(metadata.get("submitted_to_worker_at")) or now_shanghai()
        task.last_polled_at = now_shanghai()
        await db.flush()
        return False

    api_key = await db.get(ApiKey, task.api_key_id)
    if not api_key:
        task.status = "failed"
        task.error_message = "API 密钥不存在，无法提交媒体任务"
        task.completed_at = now_shanghai()
        return True

    lease_id = str(uuid.uuid4())
    submit_started_at = now_shanghai()
    metadata["phase"] = "submitting"
    metadata["submit_lease_id"] = lease_id
    metadata["submitted_to_worker_at"] = submit_started_at.isoformat()
    metadata.pop("last_submit_wait_reason", None)
    task.result_data = metadata
    task.status = "running"
    task.progress = max(task.progress or 0, 1)
    task.started_at = task.started_at or submit_started_at
    task.last_polled_at = submit_started_at
    await db.commit()

    route = await _load_media_task_route(db, task)
    if not route:
        await _fail_queued_media_task(
            db,
            task,
            api_key,
            error_message="创建任务时绑定的渠道或模型已不可用",
            error_code="route_missing",
        )
        return True

    channel, channel_model = route
    submit_slot_acquired, submit_slot, submit_slot_reason = await acquire_media_submit_slot(channel, channel_model, db=db)
    if not submit_slot_acquired:
        metadata = dict(task.result_data or {})
        metadata["phase"] = "queued"
        metadata["last_submit_wait_reason"] = submit_slot_reason
        metadata.pop("submit_lease_id", None)
        metadata.pop("submitted_to_worker_at", None)
        task.result_data = metadata
        task.status = "pending"
        task.progress = 0
        task.started_at = None
        task.last_poll_error = submit_slot_reason
        task.last_polled_at = now_shanghai()
        await db.flush()
        return False

    start_time = time.time()
    try:
        body = json.loads(task.request_body or "{}")
        if not isinstance(body, dict):
            body = {}
        upstream_data, upstream_task_id = await _submit_media_task_to_upstream(
            body,
            channel,
            channel_model,
            model_name=task.model_name or channel_model.model_name,
            request_id=task.request_id,
            db=db,
        )
        upstream_profile = (
            getattr(channel_model, "protocol_profile_resolved", None)
            or getattr(channel_model, "protocol_profile", None)
        )
        direct_image_url = (
            _extract_direct_response_image_url(upstream_data)
            if upstream_profile == "dmx_responses_image"
            else None
        )
        if direct_image_url:
            latency_ms = int((time.time() - start_time) * 1000)
            usage = upstream_data.get("usage", {}) if isinstance(upstream_data, dict) else {}
            input_tokens = int(usage.get("input_tokens", 0) or 0)
            output_tokens = int(usage.get("output_tokens", 0) or 0)
            billed_seconds = int(metadata.get("estimated_seconds") or _estimated_media_seconds(body) or 0)
            media_task_type = task.task_type or "image"
            pre_charge_amount = float(metadata.get("pre_charge_amount") or task.charge or 0.0)

            usage_log = await record_usage(
                db=db,
                request_id=task.request_id,
                api_key=api_key,
                channel_model=channel_model,
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                request_type=media_task_type,
                latency_ms=latency_ms,
                is_stream=False,
                status="success",
                billed_seconds=billed_seconds,
                apply_balance_charge=False,
                apply_channel_cost_log=False,
            )

            await settle_consumption(
                api_key,
                pre_charge_amount,
                usage_log.charge,
                request_id=task.request_id,
                task_id=task.id,
                reason=f"媒体任务提交结算: {task.model_name or task.action}",
            )

            channel_cost_log = await create_channel_cost_log(
                db,
                api_key=api_key,
                channel_model=channel_model,
                request_id=task.request_id,
                request_type=media_task_type,
                cost_amount=max(float(metadata.get("estimated_cost") or 0.0), float(usage_log.cost or 0.0)),
                billing_unit="second" if billed_seconds > 0 else "request",
                prompt_tokens=input_tokens,
                completion_tokens=output_tokens,
                billed_requests=1,
                billed_seconds=billed_seconds,
                status="confirmed",
                task_id=task.id,
            )

            now = now_shanghai()
            task.status = "success"
            task.result_url = direct_image_url
            task.result_data = _media_task_success_result_data(
                task,
                {
                    "image_url": direct_image_url,
                    "raw_response": upstream_data,
                },
            )
            task.progress = 100
            task.input_tokens = input_tokens
            task.output_tokens = output_tokens
            task.channel_cost_log_id = channel_cost_log.id if channel_cost_log else None
            task.cost = usage_log.cost
            task.charge = usage_log.charge
            task.started_at = task.started_at or now
            task.completed_at = now
            task.last_poll_error = None
            await mark_model_runtime_available(db, task.model_name or channel_model.model_name)
            return True

        if not upstream_task_id:
            if upstream_profile == "dmx_responses_image":
                raise ValueError("上游提交成功但未返回图片 URL")
            raise ValueError("上游提交成功但未返回任务 ID")

        latency_ms = int((time.time() - start_time) * 1000)
        usage = upstream_data.get("usage", {}) if isinstance(upstream_data, dict) else {}
        input_tokens = int(usage.get("input_tokens", 0) or 0)
        output_tokens = int(usage.get("output_tokens", 0) or 0)
        billed_seconds = int(metadata.get("estimated_seconds") or _estimated_media_seconds(body) or 0)
        media_task_type = task.task_type or "video"
        pre_charge_amount = float(metadata.get("pre_charge_amount") or task.charge or 0.0)

        usage_log = await record_usage(
            db=db,
            request_id=task.request_id,
            api_key=api_key,
            channel_model=channel_model,
            prompt_tokens=input_tokens,
            completion_tokens=output_tokens,
            request_type=media_task_type,
            latency_ms=latency_ms,
            is_stream=False,
            status="running",
            billed_seconds=billed_seconds,
            apply_balance_charge=False,
            apply_channel_cost_log=False,
        )

        await settle_consumption(
            api_key,
            pre_charge_amount,
            usage_log.charge,
            request_id=task.request_id,
            task_id=task.id,
            reason=f"媒体任务提交结算: {task.model_name or task.action}",
        )

        channel_cost_log = await create_channel_cost_log(
            db,
            api_key=api_key,
            channel_model=channel_model,
            request_id=task.request_id,
            request_type=media_task_type,
            cost_amount=max(float(metadata.get("estimated_cost") or 0.0), float(usage_log.cost or 0.0)),
            billing_unit="second" if billed_seconds > 0 else "request",
            prompt_tokens=input_tokens,
            completion_tokens=output_tokens,
            billed_requests=1,
            billed_seconds=billed_seconds,
            status="estimated",
            task_id=task.id,
        )

        next_metadata = dict(task.result_data or {})
        next_metadata["phase"] = "running"
        next_metadata["storage_policy"] = next_metadata.get("storage_policy") or _EXTERNAL_ONLY_STORAGE_POLICY
        next_metadata["provider_binding_id"] = next_metadata.get("provider_binding_id") or getattr(channel_model, "id", None)
        next_metadata.pop("submit_lease_id", None)
        task.result_data = next_metadata
        task.upstream_task_id = upstream_task_id
        task.status = "running"
        task.progress = max(task.progress or 0, 5)
        task.input_tokens = input_tokens
        task.output_tokens = output_tokens
        task.channel_cost_log_id = channel_cost_log.id if channel_cost_log else None
        task.cost = usage_log.cost
        task.charge = usage_log.charge
        task.started_at = task.started_at or now_shanghai()
        task.last_poll_error = None
        await mark_model_runtime_available(db, task.model_name or channel_model.model_name)
        return True

    except HTTPException as exc:
        error_message = str(exc.detail or "媒体任务提交失败")
        await _fail_queued_media_task(
            db,
            task,
            api_key,
            error_message=error_message,
            error_code="upstream_rejected",
            detail={"status_code": exc.status_code, "detail": exc.detail},
        )
        await mark_model_runtime_unavailable(db, task.model_name or channel_model.model_name, error_message)
        return True
    except Exception as exc:
        public_error = concise_model_error(exc, "媒体任务提交失败")
        logger.error("Queued media submit failed: task=%s error=%s", task.id, exc)
        await _fail_queued_media_task(
            db,
            task,
            api_key,
            error_message=public_error,
            error_code="submit_exception",
            detail=str(exc),
        )
        await mark_model_runtime_unavailable(db, task.model_name or channel_model.model_name, public_error)
        return True
    finally:
        await release_media_submit_slot(submit_slot)


# ── 视频模型：查询任务状态 ──

async def _handle_video_query(request: Request | None, body: dict, api_key: ApiKey, db: AsyncSession, model_name: str):
    """查询视频任务状态，转发到上游 -get 接口"""
    import httpx

    task_id_input = body.get("input", "")
    cache_video_to_platform = _should_cache_video_to_platform(request, body)

    # 先查本地任务记录
    task_result = await db.execute(
        select(AsyncTask).where(
            AsyncTask.id == task_id_input,
            AsyncTask.user_id == api_key.user_id,
        )
    )
    task = task_result.scalar_one_or_none()
    task_channel = await _task_channel_for_super_admin(db, api_key=api_key, task=task)

    # 如果任务已完成，检查是否需要下载视频到本地
    if task and task.status in ("success", "failed"):
        # 如果视频URL还是外部URL，尝试下载到本地
        if cache_video_to_platform and task.status == "success" and task.result_url and not task.result_url.startswith("/videos/"):
            try:
                from app.core.video_storage import download_video
                local_url = await download_video(task, db)
                if local_url:
                    await db.commit()
            except Exception:
                pass  # 下载失败不影响返回

        return attach_actual_channel_name({
            "id": task.id,
            "object": "response",
            "status": "completed" if task.status == "success" else "failed",
            "model": task.model_name,
            "task_id": task.id,
            "result_url": task.result_url,
            "result_data": task.result_data,
            "error": task.error_message,
        }, api_key=api_key, channel=task_channel)

    if task and task.status in ("pending", "running"):
        # 优先暴露本地任务状态，避免用户前台轮询因为上游短暂 4xx/5xx 就误判“失败”。
        local_response = {
            "id": task.id,
            "object": "response",
            "status": "running",
            "model": task.model_name,
            "task_id": task.id,
            "result_url": task.result_url,
            "result_data": task.result_data,
            "error": None,
        }
        if task.last_poll_error:
            local_response["diagnostic"] = task.last_poll_error
        if task.poll_failures:
            local_response["poll_failures"] = task.poll_failures
        return attach_actual_channel_name(local_response, api_key=api_key, channel=task_channel)

    if task and task.status in ("pending", "running"):
        # 优先暴露本地任务状态，避免用户前台轮询因为上游短暂 4xx/5xx 就误判“失败”。
        local_response = {
            "id": task.id,
            "object": "response",
            "status": "running",
            "model": task.model_name,
            "task_id": task.id,
            "result_url": task.result_url,
            "result_data": task.result_data,
            "error": None,
        }
        if task.last_poll_error:
            local_response["diagnostic"] = task.last_poll_error
        if task.poll_failures:
            local_response["poll_failures"] = task.poll_failures
        return local_response

    # 查上游
    upstream_task_id = task.upstream_task_id if task else task_id_input

    # 找渠道（用基础模型名）
    base_model = task.model_name if task else _base_model_for_get(model_name)
    channel_result = await ChannelRouter.select_channel(db, base_model)
    if not channel_result:
        await mark_model_all_channels_unavailable(db, base_model, "无可用渠道")
        raise HTTPException(502, model_recheck_guidance(base_model, "无可用渠道"))

    channel, _ = channel_result
    base_url = channel.base_url.rstrip("/").replace("/v1", "")
    headers = bearer_auth_headers(channel.api_key)

    # 构建 -get 查询模型名
    src_model = (task.model_name if task else base_model).lower()
    if "seedance" in src_model:
        get_model = "seedance-2-0-get" if _is_seedance_20_model(src_model) else "seedance-get"
    elif "wan" in src_model:
        get_model = "wan2.6-get"
    elif "sora" in src_model:
        get_model = "sora-get"
    elif "kling" in src_model:
        get_model = "kling-v3-get" if "v3" in src_model else "kling-text2video-get"
    elif "vidu" in src_model:
        get_model = "vidu-get"
    else:
        parts = src_model.rsplit("-", 1)
        get_model = parts[0] + "-get" if len(parts) > 1 else model_name

    try:
        is_seedance = "seedance" in get_model.lower()
        # DMX 的 Vidu 查询同样使用 SSE；不带 stream 会返回不兼容的普通响应格式。
        is_vidu_query = get_model.strip().lower() == "vidu-get"
        request_body = {"model": get_model, "input": upstream_task_id}
        upstream_data = {}
        if is_seedance or is_vidu_query:
            request_body["stream"] = True

        query_timeout = await _video_request_timeout_seconds(channel, "query", db=db)
        async with httpx.AsyncClient(timeout=httpx.Timeout(query_timeout, connect=10.0)) as client:
            resp = await client.post(
                f"{base_url}/v1/responses",
                headers=headers,
                json=request_body,
            )

        if resp.status_code >= 400:
            upstream_error_raw = _extract_upstream_error_detail(resp)
            upstream_error = concise_model_error(f"HTTP {resp.status_code}: {upstream_error_raw}", "视频任务查询失败")
            logger.warning(
                "Video query upstream returned error: model=%s get_model=%s upstream_task_id=%s status=%s response=%s",
                task.model_name if task else model_name,
                get_model,
                upstream_task_id,
                resp.status_code,
                resp.text[:500],
            )
            detail_lower = f"{resp.text} {upstream_error_raw}".lower()
            is_failed = (
                "dmxapi_task_failed" in detail_lower
                or "upstream_failed" in detail_lower
                or "任务失败" in upstream_error_raw
                or "status=FAILED" in upstream_error_raw
                or '"task_status":"failed"' in detail_lower
            )
            if is_failed:
                if task:
                    task.status = "failed"
                    task.error_message = f"上游任务失败：{upstream_error or '视频生成失败'}"
                    task.last_poll_error = f"上游查询返回 HTTP {resp.status_code}: {upstream_error}"
                    task.completed_at = now_shanghai()
                    await db.flush()
                return attach_actual_channel_name({
                    "id": task.id if task else "",
                    "status": "failed",
                    "error": upstream_error or "上游任务失败",
                    "diagnostic": upstream_error or f"查询失败: HTTP {resp.status_code}",
                    "upstream_error": upstream_error,
                }, api_key=api_key, channel=task_channel)
            return attach_actual_channel_name({
                "id": task.id if task else "",
                "status": "running",
                "error": None,
                "diagnostic": f"查询失败: HTTP {resp.status_code}: {upstream_error}",
                "upstream_error": upstream_error,
            }, api_key=api_key, channel=task_channel)

        # 解析状态和结果
        status = "running"
        result_url = None
        result_data = None
        error_msg = None

        # ── seedance SSE 格式 ──
        if is_seedance:
            resp_text = resp.text
            result_url = _extract_seedance_video_url(resp_text)

            if result_url:
                status = "success"
                result_data = {"video_url": result_url}
            elif "in_progress" in resp_text or "PENDING" in resp_text:
                status = "running"
            elif "failed" in resp_text.lower():
                status = "failed"
                error_msg = "视频生成失败"
        elif is_vidu_query:
            # DMX 的 `vidu-get` 返回 SSE 文本，例如：
            # "视频URL: https://...mp4"。这不是 OpenAI Responses 的 JSON output 结构。
            resp_text = resp.text
            result_url = _extract_seedance_video_url(resp_text)

            if result_url:
                status = "success"
                result_data = {"video_url": result_url}
            elif any(marker in resp_text.lower() for marker in ("视频生成失败", "任务失败", "积分不足", "余额不足", "creditinsufficient")):
                status = "failed"
                error_msg = "Vidu 视频生成失败"
        else:
            # ── wan/其他 JSON 格式 ──
            upstream_data = resp.json()
            output = upstream_data.get("output", [])
            for item in output:
                content = item.get("content", [])
                for c in content:
                    text = c.get("text", "")
                    if text:
                        try:
                            parsed = json.loads(text)
                            task_status = parsed.get("task_status", "")
                            if task_status == "SUCCEEDED":
                                status = "success"
                                result_url = parsed.get("video_url") or parsed.get("image_url")
                                result_data = parsed
                            elif task_status == "FAILED":
                                status = "failed"
                                error_msg = parsed.get("message", "任务失败")
                            # RUNNING/PENDING → stay running
                        except json.JSONDecodeError:
                            pass

        # 更新本地任务
        if task:
            from datetime import datetime, timezone
            if status == "success":
                task.status = "success"
                task.result_url = result_url
                task.result_data = result_data
                task.progress = 100
                task.completed_at = now_shanghai()
                if cache_video_to_platform and result_url and not result_url.startswith("/videos/"):
                    try:
                        from app.core.video_storage import download_video
                        local_url = await download_video(task, db)
                        if local_url:
                            result_url = local_url
                            result_data = task.result_data
                    except Exception:
                        pass
            elif status == "failed":
                task.status = "failed"
                task.error_message = error_msg
                task.completed_at = now_shanghai()
            else:
                task.progress = min(task.progress + 10, 90)  # 渐进进度

        return attach_actual_channel_name({
            "id": task.id if task else "",
            "object": "response",
            "status": "completed" if status == "success" else status,
            "model": task.model_name if task else base_model,
            "task_id": task.id if task else "",
            "result_url": result_url,
            "result_data": result_data,
            "error": error_msg,
            "output": upstream_data.get("output", []),
            "usage": upstream_data.get("usage", {}),
        }, api_key=api_key, channel=task_channel)

    except Exception as e:
        public_error = concise_model_error(e, "视频任务查询失败")
        logger.error(f"Video query failed: {e}")
        return attach_actual_channel_name(
            {"id": task.id if task else "", "status": "running", "error": public_error},
            api_key=api_key,
            channel=task_channel,
        )


# ── Chat 流式处理 ──

async def _handle_stream(provider, chat_body, response_id, channel_model):
    """流式 Responses API"""
    chat_body["stream"] = True

    async def generate():
        yield f"event: response.created\ndata: {json.dumps({'type': 'response.created', 'response': {'id': response_id, 'object': 'response', 'status': 'in_progress'}})}\n\n"

        content_parts = []
        try:
            async for chunk_str in provider.chat_completions_stream(chat_body):
                if not chunk_str.startswith("data: ") or chunk_str.strip() == "data: [DONE]":
                    if chunk_str.strip() == "data: [DONE]":
                        break
                    continue

                try:
                    chunk = json.loads(chunk_str[6:])
                    choices = chunk.get("choices", [])
                    if choices:
                        delta = choices[0].get("delta", {})
                        text = delta.get("content", "")
                        if text:
                            content_parts.append(text)
                            event = {"type": "response.output_text.delta", "delta": text}
                            yield f"event: response.output_text.delta\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                except (json.JSONDecodeError, KeyError):
                    pass
        except Exception as e:
            public_error = concise_model_error(e)
            failed_event = {
                "type": "response.failed",
                "response": {"id": response_id, "object": "response", "status": "failed"},
                "error": {"message": public_error},
            }
            yield f"event: response.failed\ndata: {json.dumps(failed_event, ensure_ascii=False)}\n\n"
            return

        full_text = "".join(content_parts)
        done_event = {
            "type": "response.completed",
            "response": {
                "id": response_id, "object": "response", "status": "completed",
                "model": channel_model.model_name,
                "output": [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": full_text}]}],
            },
        }
        yield f"event: response.completed\ndata: {json.dumps(done_event, ensure_ascii=False)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
