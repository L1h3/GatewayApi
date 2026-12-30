"""媒体任务后台轮询器

定期查询上游获取图片/视频生成任务的状态更新。
确保即使用户关闭浏览器，任务也能正常完成。
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import async_session
from app.models.api_key import ApiKey
from app.models.task import AsyncTask
from app.models.channel import Channel
from app.models.published_model import ModelProvider, PublishedModel
from app.core.channel_costs import confirm_channel_cost_log, reverse_channel_cost_log
from app.core.billing import refund_consumption, update_usage_log_by_request_id
from app.core.model_availability import mark_model_runtime_available, mark_model_runtime_unavailable
from app.core.model_protocols import is_kling_image_profile, is_vidu_media_profile
from app.core.runtime_config import get_runtime_float_config, get_runtime_int_config
from app.core.task_error_logs import create_task_error_log_if_missing
from app.core.upstream_headers import bearer_auth_headers
from app.core.video_storage import cache_video_url
from app.providers import get_provider
from app.config import get_settings, now_shanghai

logger = logging.getLogger(__name__)

# 普通轮询异常不能直接判任务失败；视频生成本身可能很慢，且上游查询接口会短暂抖动。
# 只有上游明确 FAILED 或超过任务总超时窗口后最终查询仍未完成，才把任务标失败。
MAX_POLL_FAILURES = 0
DEFAULT_TASK_TIMEOUT_MINUTES = 10
DEFAULT_POLL_TASK_TIMEOUT_SECONDS = 30
DEFAULT_POLL_TASK_BATCH_SIZE = 10
CACHE_RETRY_WINDOW_HOURS = 24
CACHE_RETRY_MAX_ATTEMPTS = 10
CACHE_RETRY_BATCH_SIZE = 10
PLAYGROUND_BROWSER_LOCAL_POLICY = "browser_local"
PLATFORM_CACHE_STORAGE_POLICY = "platform_cache"
MEDIA_TASK_TYPES = ("video", "image")
MEDIA_RESULT_METADATA_KEYS = (
    "storage_policy",
    "provider_binding_id",
    "upstream_model",
    "estimated_cost",
    "estimated_seconds",
    "pre_charge_amount",
    "submitted_to_worker_at",
)


def _positive_int(value: object, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


async def _task_timeout_minutes(*, db=None) -> int:
    return await get_runtime_int_config(
        "media_task_total_timeout_minutes",
        _positive_int(get_settings().MEDIA_TASK_TOTAL_TIMEOUT_MINUTES, DEFAULT_TASK_TIMEOUT_MINUTES),
        db=db,
        min_value=1,
    )


async def _task_timeout_delta(*, db=None) -> timedelta:
    return timedelta(minutes=await _task_timeout_minutes(db=db))


async def _task_timeout_label(*, db=None) -> str:
    return f"{await _task_timeout_minutes(db=db)} 分钟"


async def _poll_task_timeout_seconds(*, db=None) -> int:
    return await get_runtime_int_config(
        "media_poll_task_timeout_seconds",
        _positive_int(get_settings().MEDIA_POLL_TASK_TIMEOUT_SECONDS, DEFAULT_POLL_TASK_TIMEOUT_SECONDS),
        db=db,
        min_value=1,
    )


async def _poll_task_batch_size(*, db=None) -> int:
    return await get_runtime_int_config(
        "media_poll_batch_size",
        _positive_int(get_settings().MEDIA_POLL_BATCH_SIZE, DEFAULT_POLL_TASK_BATCH_SIZE),
        db=db,
        min_value=1,
    )


def _task_storage_policy(task: AsyncTask) -> str:
    try:
        body = json.loads(task.request_body or "{}")
    except Exception:
        body = {}
    metadata = body.get("metadata") if isinstance(body, dict) else {}
    if not isinstance(metadata, dict):
        metadata = {}
    result_data = task.result_data if isinstance(task.result_data, dict) else {}
    policy = (
        result_data.get("storage_policy")
        or metadata.get("media_storage_policy")
        or metadata.get("playground_storage_policy")
        or body.get("media_storage_policy")
        or body.get("playground_storage_policy")
        or body.get("storage_policy")
    )
    return str(policy or "").strip().lower()


def _success_result_data(task: AsyncTask, upstream_result_data: dict | None) -> dict:
    result_data = dict(upstream_result_data or {})
    previous = task.result_data if isinstance(task.result_data, dict) else {}
    for key in MEDIA_RESULT_METADATA_KEYS:
        value = previous.get(key)
        if value is not None and key not in result_data:
            result_data[key] = value
    result_data["phase"] = "success"
    result_data.pop("submit_lease_id", None)
    return result_data


def _task_prefers_browser_local_storage(task: AsyncTask) -> bool:
    """Playground 大资源默认只在浏览器 IndexedDB 留 blob，平台不做后台缓存。"""
    policy = _task_storage_policy(task)
    return str(policy or "").strip().lower() == PLAYGROUND_BROWSER_LOCAL_POLICY


async def _refund_failed_task_charge(db, task: AsyncTask, reason: str):
    refund_amount = float(task.charge or 0.0)
    if refund_amount <= 0 or task.refunded_at:
        return

    result = await db.execute(select(ApiKey).where(ApiKey.id == task.api_key_id))
    api_key = result.scalar_one_or_none()
    if not api_key:
        logger.warning("Skip failed task refund, api key missing: task=%s", task.id)
        return

    await refund_consumption(
        api_key,
        refund_amount,
        request_id=getattr(task, "request_id", None),
        task_id=task.id,
        reason=reason,
    )
    task.refunded_at = now_shanghai()
    task.refund_amount = refund_amount


async def _mark_task_failed(
    db,
    task: AsyncTask,
    *,
    now: datetime,
    error_message: str,
    error_code: str | None = None,
    detail: dict | str | None = None,
):
    task.status = "failed"
    task.error_message = error_message[:1000]
    task.completed_at = now
    task.last_poll_error = task.error_message if not task.last_poll_error else task.last_poll_error[:1000]
    await update_usage_log_by_request_id(
        db,
        getattr(task, "request_id", None),
        status="error",
        error_message=task.error_message,
        charge=0.0,
        cost=0.0,
        charge_source="free",
    )
    await create_task_error_log_if_missing(
        db,
        task=task,
        stage="poll",
        error_message=task.error_message,
        error_code=error_code,
        detail=detail,
    )
    if task.model_name:
        await mark_model_runtime_unavailable(
            db,
            task.model_name,
            task.error_message,
        )


async def _mark_task_success(db, task: AsyncTask):
    await update_usage_log_by_request_id(
        db,
        getattr(task, "request_id", None),
        status="success",
        error_message=None,
        charge=float(task.charge or 0.0),
        cost=float(task.cost or 0.0),
    )
    if task.model_name:
        await mark_model_runtime_available(db, task.model_name)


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

    # 格式1: 视频URL: https://...，允许 URL 中带 \u0026 这类转义签名参数
    url_match = re.search(r'视频URL:\s*(https?://\S+)', resp_text)
    if url_match:
        candidate = _normalize_seedance_video_url(url_match.group(1))
        if candidate:
            return candidate

    # 格式2: SSE data 行内 JSON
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

    # 格式3: 任意 JSON 片段中的 video_url
    url_match = re.search(r'["\']video_url["\']\s*:\s*["\']([^"\']+)["\']', resp_text)
    if url_match:
        candidate = _normalize_seedance_video_url(url_match.group(1))
        if candidate:
            return candidate

    # 格式4: 兜底匹配完整 URL，允许包含反斜杠转义参数
    for candidate in re.findall(r'https?://[^\s"\'<>]+', resp_text):
        cleaned = _normalize_seedance_video_url(candidate)
        if cleaned and any(token in cleaned.lower() for token in ['.mp4', '.mov', 'video', 'seedance']):
            return cleaned

    return None


async def _video_query_timeout_seconds(channel: Channel, *, db=None) -> float:
    settings = get_settings()
    configured = float(getattr(channel, "timeout_seconds", 0) or 0)
    runtime_timeout = await get_runtime_float_config(
        "media_query_http_timeout_seconds",
        float(settings.MEDIA_QUERY_HTTP_TIMEOUT_SECONDS or 30.0),
        db=db,
        min_value=1.0,
    )
    return max(configured, runtime_timeout)


def _get_query_model_for_video_model(model_name: str) -> str:
    """Map a submit model to the matching DMXAPI video query model."""
    n = str(model_name or "").lower()
    if "seedance" in n:
        return "seedance-2-0-get" if ("2-0" in n or "2.0" in n) else "seedance-get"
    if "wan" in n:
        return "wan2.6-get"
    if "sora" in n:
        return "sora-get"
    if "kling" in n:
        return "kling-v3-get" if "v3" in n else "kling-text2video-get"
    if "vidu" in n:
        return "vidu-get"
    parts = str(model_name or "").rsplit("-", 1)
    return parts[0] + "-get" if len(parts) > 1 else str(model_name or "") + "-get"


def _extract_upstream_error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        return (resp.text or "").strip()[:500]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("code") or data)[:500]
        return str(data.get("message") or data.get("detail") or data)[:500]
    return str(data)[:500]


def _get_query_model_for_video_model(model_name: str) -> str:
    """Map a submit model to the matching DMXAPI video query model."""
    n = str(model_name or "").lower()
    if "seedance" in n:
        return "seedance-2-0-get" if ("2-0" in n or "2.0" in n) else "seedance-get"
    if "wan" in n:
        return "wan2.6-get"
    if "sora" in n:
        return "sora-get"
    if "kling" in n:
        return "kling-v3-get" if "v3" in n else "kling-text2video-get"
    if "vidu" in n:
        return "vidu-get"
    parts = str(model_name or "").rsplit("-", 1)
    return parts[0] + "-get" if len(parts) > 1 else str(model_name or "") + "-get"


def _extract_upstream_error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        return (resp.text or "").strip()[:500]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error.get("code") or data)[:500]
        return str(data.get("message") or data.get("detail") or data)[:500]
    return str(data)[:500]


async def poll_video_tasks():
    """轮询所有进行中的媒体任务"""
    logger.info("Starting media task polling...")
    finalize_task_ids: list[str] = []

    async with async_session() as db:
        poll_batch_size = await _poll_task_batch_size(db=db)
        queued_result = await db.execute(
            select(AsyncTask.id)
            .where(
                AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
                AsyncTask.status == "pending",
                AsyncTask.upstream_task_id.is_(None),
            )
            .order_by(AsyncTask.last_polled_at.asc().nullsfirst(), AsyncTask.created_at.asc())
            .limit(poll_batch_size)
        )
        queued_task_ids = list(queued_result.scalars().all())
    if queued_task_ids:
        logger.debug("Submitting %s queued media tasks", len(queued_task_ids))

    submit_results = await asyncio.gather(
        *(_submit_queued_media_task_by_id(task_id) for task_id in queued_task_ids),
        return_exceptions=True,
    )
    for task_id, result in zip(queued_task_ids, submit_results):
        if isinstance(result, Exception):
            logger.warning("Failed to submit queued media task %s: %s", task_id, result)
        elif result:
            logger.debug("Queued media task processed: task=%s", task_id)

    async with async_session() as db:
        poll_batch_size = await _poll_task_batch_size(db=db)
        result = await db.execute(
            select(AsyncTask.id)
            .where(
                AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
                AsyncTask.status.in_(["pending", "running"]),
                AsyncTask.upstream_task_id.isnot(None),
            )
            .order_by(AsyncTask.last_polled_at.asc().nullsfirst(), AsyncTask.created_at.asc())
            .limit(poll_batch_size)
        )
        task_ids = list(result.scalars().all())
    if task_ids:
        logger.debug("Polling %s active media tasks", len(task_ids))

    poll_results = await asyncio.gather(
        *(_poll_single_task_by_id(task_id) for task_id in task_ids),
        return_exceptions=True,
    )
    for task_id, result in zip(task_ids, poll_results):
        if isinstance(result, Exception):
            logger.warning("Failed to poll media task %s: %s", task_id, result)
        elif result:
            finalize_task_ids.append(result)

    await _retry_external_video_cache()
    await asyncio.gather(
        *(_finalize_failed_task_side_effects_with_timeout(task_id) for task_id in finalize_task_ids),
        return_exceptions=True,
    )


async def _submit_queued_media_task_by_id(task_id: str) -> bool:
    from app.api.v1.responses import submit_queued_media_task

    async with async_session() as db:
        submitted = await submit_queued_media_task(db, task_id)
        await db.commit()
    return bool(submitted)


async def _finalize_failed_task_side_effects_with_timeout(task_id: str):
    try:
        await asyncio.wait_for(_finalize_failed_task_side_effects(task_id), timeout=30)
    except asyncio.TimeoutError:
        logger.warning("Finalize failed task side effects timed out: task=%s", task_id)
    except Exception as exc:
        logger.warning("Finalize failed task side effects error: task=%s error=%s", task_id, exc)


async def _poll_single_task_by_id(task_id: str) -> str | None:
    finalized_task_id: str | None = None
    cache_task_id: str | None = None
    async with async_session() as db:
        result = await db.execute(
            select(AsyncTask).where(
                AsyncTask.id == task_id,
                AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
                AsyncTask.status.in_(["pending", "running"]),
                AsyncTask.upstream_task_id.isnot(None),
            )
        )
        task = result.scalar_one_or_none()
        if not task:
            return None

        try:
            poll_timeout_seconds = await _poll_task_timeout_seconds(db=db)
            await asyncio.wait_for(_poll_single_task(db, task), timeout=poll_timeout_seconds)
            finalized_task_id = task.id if task.status in {"failed", "cancelled"} else None
            if _task_needs_platform_cache(task):
                cache_task_id = task.id
            await db.commit()
        except asyncio.TimeoutError:
            await _mark_poll_failure(db, task, f"轮询处理超时，超过 {poll_timeout_seconds} 秒未完成", now_shanghai())
            finalized_task_id = task.id if task.status in {"failed", "cancelled"} else None
            await db.commit()
            logger.warning("Media poll timed out for task %s", task.id)
        except Exception as exc:
            await db.rollback()
            logger.warning("Failed to poll media task %s: %s", task.id, exc)
            return None

    if cache_task_id:
        try:
            await _cache_video_by_task_id(cache_task_id)
        except Exception as exc:
            logger.warning("Video cache writeback failed after poll commit: task=%s error=%s", cache_task_id, exc)
    return finalized_task_id


async def _finalize_failed_task_side_effects(task_id: str):
    async with async_session() as db:
        result = await db.execute(select(AsyncTask).where(AsyncTask.id == task_id))
        task = result.scalar_one_or_none()
        if not task or task.status not in {"failed", "cancelled"}:
            return

        if task.channel_cost_log_id:
            await reverse_channel_cost_log(db, task.channel_cost_log_id, task.error_message)
        if not task.refunded_at:
            await _refund_failed_task_charge(db, task, f"媒体任务失败退款: {task.error_message or task.status}")
        await db.commit()


def _get_cache_retry_count(task: AsyncTask) -> int:
    if not isinstance(task.result_data, dict):
        return 0
    try:
        return int(task.result_data.get("cache_retry_count") or 0)
    except (TypeError, ValueError):
        return 0


def _record_cache_retry_failure(task: AsyncTask, now: datetime, error: str | None = None):
    metadata = dict(task.result_data or {})
    retry_count = _get_cache_retry_count(task) + 1
    metadata["cache_retry_count"] = retry_count
    metadata["cache_last_attempt_at"] = now.isoformat()
    metadata["cache_last_status"] = "failed"
    if error:
        metadata["cache_last_error"] = error[:500]
    else:
        metadata.setdefault("cache_last_error", "视频缓存重试未成功")
    if retry_count >= CACHE_RETRY_MAX_ATTEMPTS:
        metadata["cache_retry_exhausted"] = True
    task.result_data = metadata


def _task_needs_platform_cache(task: AsyncTask) -> bool:
    return bool(
        get_settings().PLATFORM_MEDIA_CACHE_ENABLED
        and task.task_type == "video"
        and task.status == "success"
        and task.result_url
        and not task.result_url.startswith("/videos/")
        and _task_storage_policy(task) == PLATFORM_CACHE_STORAGE_POLICY
    )


async def _cache_video_by_task_id(task_id: str, *, count_retry: bool = False) -> bool:
    async with async_session() as db:
        result = await db.execute(
            select(AsyncTask).where(
                AsyncTask.id == task_id,
                AsyncTask.task_type == "video",
                AsyncTask.status == "success",
                AsyncTask.result_url.isnot(None),
            )
        )
        task = result.scalar_one_or_none()
        if not task or not _task_needs_platform_cache(task):
            return False
        original_url = task.result_url
        result_data = dict(task.result_data or {})

    local_url, metadata, error = await cache_video_url(task_id, original_url, result_data)

    async with async_session() as db:
        result = await db.execute(
            select(AsyncTask).where(
                AsyncTask.id == task_id,
                AsyncTask.task_type == "video",
                AsyncTask.status == "success",
            )
        )
        task = result.scalar_one_or_none()
        if not task or task.result_url != original_url:
            return False

        if local_url:
            task.result_url = local_url
            if metadata is not None:
                task.result_data = metadata
            await db.commit()
            logger.info("Recovered external video cache for task %s -> %s", task.id, local_url)
            return True

        if count_retry:
            retry_count = _get_cache_retry_count(task)
            _record_cache_retry_failure(task, now_shanghai(), error)
            logger.warning(
                "Retry cache error for task %s (%s/%s): %s",
                task.id,
                retry_count + 1,
                CACHE_RETRY_MAX_ATTEMPTS,
                error or "视频缓存重试未成功",
            )
        elif metadata is not None:
            task.result_data = metadata
        await db.commit()
        return False


async def _retry_external_video_cache():
    """对最近成功但尚未缓存的平台外链视频做后台补偿重试。"""
    if not get_settings().PLATFORM_MEDIA_CACHE_ENABLED:
        return
    cutoff = now_shanghai() - timedelta(hours=CACHE_RETRY_WINDOW_HOURS)
    async with async_session() as db:
        result = await db.execute(
            select(AsyncTask.id)
            .where(
                AsyncTask.task_type == "video",
                AsyncTask.status == "success",
                AsyncTask.result_url.isnot(None),
                AsyncTask.result_url.notlike("/videos/%"),
                AsyncTask.completed_at.isnot(None),
                AsyncTask.completed_at >= cutoff,
            )
            .order_by(AsyncTask.completed_at.desc())
            .limit(CACHE_RETRY_BATCH_SIZE)
        )
        task_ids = list(result.scalars().all())
    if not task_ids:
        return
    logger.info("Retrying cache for %s successful external video task(s)", len(task_ids))

    for task_id in task_ids:
        await _cache_video_by_task_id(task_id, count_retry=True)


async def _task_model_binding(db, task: AsyncTask) -> ModelProvider | None:
    """获取创建该异步任务时所用渠道的模型绑定。

    新任务会在 ``result_data`` 中记录 binding id；历史任务没有该字段时，
    以任务的原渠道和对外模型名回查最优有效绑定，仍然不会切换到其它渠道。
    """
    metadata = task.result_data if isinstance(task.result_data, dict) else {}
    binding_id = metadata.get("provider_binding_id")
    if binding_id:
        binding = await db.get(
            ModelProvider,
            str(binding_id),
            options=(
                selectinload(ModelProvider.channel).selectinload(Channel.models),
                selectinload(ModelProvider.published_model),
            ),
        )
        if binding and binding.channel_id == task.channel_id:
            return binding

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
            selectinload(ModelProvider.published_model),
        )
        .order_by(ModelProvider.priority.asc(), ModelProvider.created_at.asc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _poll_native_media_task(
    db,
    task: AsyncTask,
    channel: Channel,
    binding: ModelProvider,
    *,
    now: datetime,
    timed_out: bool,
    timeout_label: str,
):
    """使用创建任务时的原生媒体渠道查询状态，绝不重新路由。"""
    provider_label = "Kling" if channel.provider == "kling" else "Vidu"
    try:
        # 与通用视频轮询保持一致：网络等待期间不占用数据库连接。
        await db.commit()
        result = await get_provider(channel, binding).query_media_task(task.upstream_task_id)
    except Exception as exc:
        if timed_out:
            await _mark_task_failed(
                db,
                task,
                now=now,
                error_message=f"{provider_label} 任务轮询超时，超过 {timeout_label}未完成",
                error_code="poll_timeout",
                detail=str(exc),
            )
            return
        await _mark_poll_failure(db, task, f"{provider_label} 轮询异常：{exc}", now)
        return

    task.poll_failures = 0
    task.last_poll_error = None
    status = result.get("status")
    if status == "success":
        task.status = "success"
        task.result_url = result.get("result_url")
        task.result_data = _success_result_data(task, result.get("result_data"))
        task.progress = 100
        task.completed_at = now
        if task.channel_cost_log_id:
            await confirm_channel_cost_log(db, task.channel_cost_log_id, task.cost or None)
        await _mark_task_success(db, task)
        logger.info("%s task %s completed", provider_label, task.id)
        return

    if status == "failed":
        await _mark_task_failed(
            db,
            task,
            now=now,
            error_message=result.get("error_message") or f"{provider_label} 任务失败",
            error_code="upstream_failed",
            detail=result.get("result_data"),
        )
        return

    if timed_out:
        await _mark_task_failed(
            db,
            task,
            now=now,
            error_message=f"{provider_label} 任务轮询超时，超过 {timeout_label}未完成",
            error_code="poll_timeout",
            detail=result.get("result_data"),
        )
        return

    if task.status == "pending":
        task.status = "running"
    task.progress = min((task.progress or 0) + 5, 90)


async def _poll_single_task(db, task: AsyncTask):
    """轮询单个视频任务"""
    now = now_shanghai()
    task.last_polled_at = now

    started_at = task.started_at or task.created_at
    task_timeout_delta = await _task_timeout_delta(db=db)
    timeout_label = await _task_timeout_label(db=db)
    timed_out = bool(started_at and now - started_at > task_timeout_delta)
    if timed_out:
        logger.warning("Video task %s reached timeout window; checking upstream one last time", task.id)

    # 获取渠道信息
    ch_result = await db.execute(
        select(Channel).where(Channel.id == task.channel_id)
    )
    channel = ch_result.scalar_one_or_none()
    if not channel:
        await _mark_task_failed(
            db,
            task,
            now=now,
            error_message="渠道不存在",
            error_code="channel_missing",
        )
        return

    binding = await _task_model_binding(db, task)
    profile = getattr(binding, "protocol_profile_resolved", None) if binding else None
    if (
        (channel.provider == "vidu" and is_vidu_media_profile(profile))
        or (channel.provider == "kling" and is_kling_image_profile(profile))
    ):
        await _poll_native_media_task(
            db,
            task,
            channel,
            binding,
            now=now,
            timed_out=timed_out,
            timeout_label=timeout_label,
        )
        return

    base_url = channel.base_url.rstrip("/").replace("/v1", "")
    headers = bearer_auth_headers(channel.api_key)
    query_timeout = await _video_query_timeout_seconds(channel, db=db)

    # 从模型名推断 -get 模型
    model_name = task.model_name or ""
    get_model = _get_query_model_for_video_model(model_name)

    try:
        is_seedance = "seedance" in get_model.lower()
        # DMX 的 Vidu 查询与 Seedance 一样是 SSE，而不是标准 Responses JSON。
        is_vidu_query = get_model.strip().lower() == "vidu-get"
        request_body = {"model": get_model, "input": task.upstream_task_id}
        if is_seedance or is_vidu_query:
            request_body["stream"] = True

        # last_polled_at 已更新，提交后释放 DB 连接，再等待上游慢查询。
        await db.commit()
        async with httpx.AsyncClient(timeout=httpx.Timeout(query_timeout, connect=10.0)) as client:
            resp = await client.post(
                f"{base_url}/v1/responses",
                headers=headers,
                json=request_body,
            )

        if resp.status_code >= 400:
            detail = resp.text[:500]
            upstream_error = _extract_upstream_error_message(resp)
            logger.warning(
                "Video poll upstream returned error: task=%s model=%s get_model=%s status=%s response=%s",
                task.id,
                task.model_name,
                get_model,
                resp.status_code,
                detail,
            )
            detail_lower = detail.lower()
            # 对上游已经明确判定失败的任务，立即收口，不再继续假装“生成中”。
            if (
                "upstream_failed" in detail_lower
                or "dmxapi_task_failed" in detail_lower
                or "视频生成任务失败" in detail
                or "任务失败" in upstream_error
                or "status=FAILED" in upstream_error
                or '"task_status":"failed"' in detail_lower
                or '"code":"upstream_failed"' in detail_lower
            ):
                task.last_poll_error = f"上游轮询返回 HTTP {resp.status_code}: {upstream_error or detail}"
                await _mark_task_failed(
                    db,
                    task,
                    now=now,
                    error_message=f"上游任务失败: {upstream_error or '视频生成失败'}",
                    error_code="upstream_failed",
                    detail={"http_status": resp.status_code, "response": detail, "message": upstream_error},
                )
                return

            # 某些上游在任务刚提交后短时间内会返回 400/404，先按可恢复错误处理，不立即判失败。
            if timed_out:
                await _mark_task_failed(
                    db,
                    task,
                    now=now,
                    error_message=f"任务轮询超时，超过 {timeout_label}未完成；最终查询返回 HTTP {resp.status_code}",
                    error_code="poll_timeout",
                    detail={"http_status": resp.status_code, "response": detail},
                )
                return
            await _mark_poll_failure(db, task, f"上游轮询返回 HTTP {resp.status_code}: {detail}", now)
            return

        task.poll_failures = 0
        task.last_poll_error = None

        resp_text = resp.text

        # ── seedance SSE 格式解析 ──
        if is_seedance:
            logger.debug(f"Seedance task {task.id} response: {resp_text[:500]}")
            video_url = _extract_seedance_video_url(resp_text)

            if video_url:
                task.status = "success"
                task.result_url = video_url
                task.result_data = _success_result_data(task, {"video_url": video_url})
                task.progress = 100
                task.completed_at = now
                if task.channel_cost_log_id:
                    await confirm_channel_cost_log(db, task.channel_cost_log_id, task.cost or None)
                await _mark_task_success(db, task)
                logger.info(f"Video task {task.id} (seedance) completed: {video_url[:80]}...")
            elif "in_progress" in resp_text or "PENDING" in resp_text or "running" in resp_text.lower():
                if timed_out:
                    await _mark_task_failed(
                        db,
                        task,
                        now=now,
                        error_message=f"任务轮询超时，超过 {timeout_label}未完成；最终查询仍未完成",
                        error_code="poll_timeout",
                        detail=resp_text[:1000],
                    )
                    return
                if task.status == "pending":
                    task.status = "running"
                task.progress = min(task.progress + 10, 90)
            elif "failed" in resp_text.lower() or "error" in resp_text.lower():
                await _mark_task_failed(
                    db,
                    task,
                    now=now,
                    error_message="视频生成失败",
                    error_code="upstream_failed",
                    detail=resp_text[:1000],
                )
            elif timed_out:
                await _mark_task_failed(
                    db,
                    task,
                    now=now,
                    error_message=f"任务轮询超时，超过 {timeout_label}未完成；最终查询未返回视频 URL",
                    error_code="poll_timeout",
                    detail=resp_text[:1000],
                )
            return

        # ── DMX Vidu SSE 格式解析 ──
        if is_vidu_query:
            logger.debug(f"Vidu task {task.id} response: {resp_text[:500]}")
            video_url = _extract_seedance_video_url(resp_text)

            if video_url:
                task.status = "success"
                task.result_url = video_url
                task.result_data = _success_result_data(task, {"video_url": video_url})
                task.progress = 100
                task.completed_at = now
                if task.channel_cost_log_id:
                    await confirm_channel_cost_log(db, task.channel_cost_log_id, task.cost or None)
                await _mark_task_success(db, task)
                logger.info(f"Video task {task.id} (vidu) completed: {video_url[:80]}...")
            elif any(marker in resp_text.lower() for marker in ("视频生成失败", "任务失败", "积分不足", "余额不足", "creditinsufficient")):
                await _mark_task_failed(
                    db,
                    task,
                    now=now,
                    error_message="Vidu 视频生成失败",
                    error_code="upstream_failed",
                    detail=resp_text[:1000],
                )
            elif timed_out:
                await _mark_task_failed(
                    db,
                    task,
                    now=now,
                    error_message=f"任务轮询超时，超过 {timeout_label}未完成；最终查询未返回视频 URL",
                    error_code="poll_timeout",
                    detail=resp_text[:1000],
                )
            else:
                if task.status == "pending":
                    task.status = "running"
                task.progress = min(task.progress + 10, 90)
            return

        # ── wan/其他 JSON 格式解析 ──
        data = resp.json()
        saw_running = False
        saw_terminal = False
        output = data.get("output", [])
        for item in output:
            content = item.get("content", [])
            for c in content:
                text = c.get("text", "")
                if not text:
                    continue
                try:
                    parsed = json.loads(text)
                    task_status = parsed.get("task_status", "")

                    if task_status == "SUCCEEDED":
                        saw_terminal = True
                        video_url = parsed.get("video_url") or parsed.get("image_url")
                        task.status = "success"
                        task.result_url = video_url
                        task.result_data = _success_result_data(task, parsed)
                        task.progress = 100
                        task.completed_at = now
                        if task.channel_cost_log_id:
                            await confirm_channel_cost_log(db, task.channel_cost_log_id, task.cost or None)
                        await _mark_task_success(db, task)
                        logger.info(f"Video task {task.id} completed: {video_url[:80] if video_url else 'N/A'}...")

                    elif task_status == "FAILED":
                        saw_terminal = True
                        await _mark_task_failed(
                            db,
                            task,
                            now=now,
                            error_message=parsed.get("message", "上游任务失败"),
                            error_code="upstream_failed",
                            detail=parsed,
                        )

                    elif task_status in ("RUNNING", "PENDING"):
                        saw_running = True
                        if task.status == "pending":
                            task.status = "running"
                        task.progress = min(task.progress + 5, 90)

                except json.JSONDecodeError:
                    pass
        if timed_out and not saw_terminal:
            await _mark_task_failed(
                db,
                task,
                now=now,
                error_message=(
                    f"任务轮询超时，超过 {timeout_label}未完成；最终查询仍未完成"
                    if saw_running
                    else f"任务轮询超时，超过 {timeout_label}未完成；最终查询未返回结果"
                ),
                error_code="poll_timeout",
                detail=data,
            )

    except Exception as e:
        await _mark_poll_failure(db, task, str(e), now)


async def _mark_poll_failure(db, task: AsyncTask, error: str, now: datetime):
    task.poll_failures = (task.poll_failures or 0) + 1
    task.last_poll_error = error[:500]
    logger.debug(f"Poll error for task {task.id}: {task.last_poll_error}")
    if task.status == "pending":
        task.status = "running"

    await create_task_error_log_if_missing(
        db,
        task=task,
        stage="poll_retry",
        error_message="轮询出现可恢复异常，系统正在自动重试",
        error_code="poll_retry",
        detail={"poll_failures": task.poll_failures, "last_poll_error": task.last_poll_error},
    )
