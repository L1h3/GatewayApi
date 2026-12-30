"""异步任务服务 — 提交、轮询、结果获取"""

import json
import logging
import uuid
from datetime import timedelta
from pathlib import PurePosixPath

from sqlalchemy import select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import AsyncTask
from app.config import now_shanghai, serialize_shanghai_datetime

logger = logging.getLogger(__name__)
PLAYGROUND_BROWSER_LOCAL_POLICY = "browser_local"
EXTERNAL_ONLY_STORAGE_POLICY = "external_only"
PLATFORM_CACHE_STORAGE_POLICY = "platform_cache"
MEDIA_WORKER_START_GRACE_PERIOD = timedelta(minutes=1)
MEDIA_WORKER_POLL_STALE_AFTER = timedelta(minutes=3)


def _task_request_body(task: AsyncTask) -> dict:
    try:
        body = json.loads(task.request_body or "{}")
    except Exception:
        body = {}
    return body if isinstance(body, dict) else {}


def _task_storage_policy(task: AsyncTask) -> str:
    body = _task_request_body(task)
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


def _task_playground_run_id(task: AsyncTask) -> str:
    body = _task_request_body(task)
    metadata = body.get("metadata") if isinstance(body, dict) else {}
    if not isinstance(metadata, dict):
        metadata = {}
    return str(metadata.get("playground_run_id") or body.get("playground_run_id") or "")


def _active_video_worker_diagnostic(task: AsyncTask, current_time) -> str | None:
    if task.task_type not in {"video", "image"}:
        return None
    if task.status not in {"pending", "running"}:
        return None

    result_data = task.result_data if isinstance(task.result_data, dict) else {}
    if not getattr(task, "upstream_task_id", None):
        phase = str(result_data.get("phase") or "queued")
        if phase == "submitting":
            return "后台正在提交上游，请稍后刷新"
        last_wait_reason = result_data.get("last_submit_wait_reason")
        if last_wait_reason:
            return f"已接单，等待后台提交：{last_wait_reason}"
        return "已接单，等待后台提交上游"

    last_polled_at = getattr(task, "last_polled_at", None)
    if last_polled_at:
        if current_time - last_polled_at >= MEDIA_WORKER_POLL_STALE_AFTER:
            return "后台处理可能中断，请稍后刷新；如果长期停留，请联系管理员检查后台 worker 服务"
        return None

    submitted_at = task.started_at or task.created_at
    if submitted_at and current_time - submitted_at >= MEDIA_WORKER_START_GRACE_PERIOD:
        return "后台处理暂未开始，请稍后刷新；如果长期停留，请联系管理员检查后台 worker 服务是否已启动"
    return None


async def create_task(
    db: AsyncSession,
    task_type: str,
    user_id: str,
    api_key_id: str,
    request_body: str | None = None,
    action: str | None = None,
    parent_task_id: str | None = None,
    channel_id: str | None = None,
    idempotency_key: str | None = None,
) -> AsyncTask:
    """创建异步任务"""
    # 幂等检查
    if idempotency_key:
        result = await db.execute(
            select(AsyncTask).where(AsyncTask.idempotency_key == idempotency_key)
        )
        existing = result.scalar_one_or_none()
        if existing:
            return existing

    task = AsyncTask(
        id=str(uuid.uuid4()),
        task_type=task_type,
        user_id=user_id,
        api_key_id=api_key_id,
        channel_id=channel_id,
        request_body=request_body,
        action=action or "imagine",
        parent_task_id=parent_task_id,
        idempotency_key=idempotency_key,
    )
    db.add(task)
    await db.flush()
    return task


async def get_task(db: AsyncSession, task_id: str, user_id: str | None = None) -> AsyncTask | None:
    """获取任务（可选用户过滤）"""
    query = select(AsyncTask).where(AsyncTask.id == task_id)
    if user_id:
        query = query.where(AsyncTask.user_id == user_id)
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def list_tasks(
    db: AsyncSession,
    user_id: str | None = None,
    task_type: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[AsyncTask]:
    """列出任务"""
    query = select(AsyncTask).order_by(AsyncTask.created_at.desc())
    if user_id:
        query = query.where(AsyncTask.user_id == user_id)
    if task_type:
        query = query.where(AsyncTask.task_type == task_type)
    if status:
        query = query.where(AsyncTask.status == status)
    query = query.offset(offset).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


async def update_task_status(
    db: AsyncSession,
    task_id: str,
    status: str,
    progress: int | None = None,
    result_data: dict | None = None,
    result_url: str | None = None,
    error_message: str | None = None,
    cost: float = 0.0,
    charge: float = 0.0,
):
    """更新任务状态"""
    values = {"status": status}
    if progress is not None:
        values["progress"] = progress
    if result_data is not None:
        values["result_data"] = result_data
    if result_url is not None:
        values["result_url"] = result_url
    if error_message is not None:
        values["error_message"] = error_message

    now = now_shanghai()
    if status == "running":
        values["started_at"] = now
    elif status in ("success", "failed", "cancelled"):
        values["completed_at"] = now
        if cost:
            values["cost"] = cost
        if charge:
            values["charge"] = charge

    await db.execute(
        sa_update(AsyncTask).where(AsyncTask.id == task_id).values(**values)
    )
    await db.flush()


async def cancel_task(db: AsyncSession, task_id: str, user_id: str) -> bool:
    """取消任务"""
    task = await get_task(db, task_id, user_id)
    if not task:
        return False
    if task.status not in ("pending", "running"):
        return False

    await update_task_status(db, task_id, "cancelled")
    return True


def public_task_to_dict(task: AsyncTask) -> dict:
    """将异步任务映射为对 API 调用方稳定的公开结果。

    ``result_data``、上游任务 ID、存储诊断和内部计费明细都只服务于平台轮询、
    运营后台与排障。它们会随着渠道而变化，不能成为外部 API 的承诺。
    所有调用方统一使用这里的生命周期字段查询图片、视频等异步结果。
    """
    result_url = task.result_url or task.mj_image_url
    progress = max(0, min(100, int(task.progress or 0)))
    return {
        "id": task.id,
        "task_type": task.task_type,
        "model_name": getattr(task, "model_name", None),
        "action": task.action,
        "status": task.status,
        "progress": progress,
        "result_url": result_url,
        "error_message": task.error_message,
        "created_at": serialize_shanghai_datetime(task.created_at),
        "started_at": serialize_shanghai_datetime(task.started_at),
        "completed_at": serialize_shanghai_datetime(task.completed_at),
    }


def task_to_dict(task: AsyncTask) -> dict:
    """任务转字典"""
    current_time = now_shanghai()
    result_url = task.result_url
    result_data = task.result_data
    is_video = task.task_type == "video"
    storage_policy = _task_storage_policy(task) if is_video else ""
    browser_local_storage = storage_policy == PLAYGROUND_BROWSER_LOCAL_POLICY
    playground_run_id = _task_playground_run_id(task) if browser_local_storage else ""
    is_local_video = bool(is_video and result_url and result_url.startswith("/videos/"))
    is_external_video = bool(is_video and result_url and not result_url.startswith("/videos/"))
    result_expired_likely = bool(task.status == "success" and is_external_video and not browser_local_storage)
    completed_or_created_at = task.completed_at or task.created_at
    is_recent_external_video = bool(
        is_external_video
        and completed_or_created_at
        and (current_time - completed_or_created_at) <= timedelta(hours=24)
    )
    cache_last_error = (
        (result_data or {}).get("cache_last_error")
        if isinstance(result_data, dict)
        else None
    )
    cache_retry_exhausted = bool(
        isinstance(result_data, dict) and result_data.get("cache_retry_exhausted")
    )
    storage_backend = (result_data or {}).get("storage_backend") if isinstance(result_data, dict) else None
    object_key = (result_data or {}).get("object_key") if isinstance(result_data, dict) else None
    inferred_object_key = PurePosixPath(result_url).name if is_local_video and result_url else None
    storage_status = None
    result_source = None
    if is_local_video:
        result_source = PLATFORM_CACHE_STORAGE_POLICY
        # 历史任务可能只有 /videos/ URL，但没有完整的存储元数据。
        if storage_backend == "minio":
            storage_status = "历史平台缓存"
            if not object_key:
                object_key = inferred_object_key
        elif storage_backend:
            storage_status = storage_backend
        elif object_key:
            storage_status = "历史平台缓存"
            storage_backend = "minio"
        else:
            storage_status = "平台存储记录异常"
    elif is_external_video and browser_local_storage:
        result_source = PLAYGROUND_BROWSER_LOCAL_POLICY
        storage_status = "浏览器本地"
    elif is_external_video:
        result_source = EXTERNAL_ONLY_STORAGE_POLICY
        storage_status = "上游外链"
    result_diagnostic = None
    if browser_local_storage and task.status == "success" and is_external_video:
        result_diagnostic = "测试广场本地模式：浏览器可缓存；平台仅保留上游外链，链接可能过期"
    elif cache_retry_exhausted and storage_policy == PLATFORM_CACHE_STORAGE_POLICY:
        result_diagnostic = f"历史平台缓存失败，当前仅保留上游外链：{cache_last_error}" if cache_last_error else "历史平台缓存失败，当前仅保留上游外链"
    elif is_recent_external_video:
        result_diagnostic = "上游外链可能过期，请及时下载保存；平台仅保留任务记录"
    elif result_expired_likely:
        result_diagnostic = "上游外链可能已过期；平台仅保留任务记录用于排障和对账"
    elif is_local_video and not storage_backend and not object_key:
        result_diagnostic = "历史任务缺少存储元数据，当前无法确认平台副本是否仍可用"
    elif worker_diagnostic := _active_video_worker_diagnostic(task, current_time):
        result_diagnostic = worker_diagnostic
    elif is_video and getattr(task, "last_poll_error", None):
        result_diagnostic = getattr(task, "last_poll_error", None)

    return {
        "id": task.id,
        "request_id": getattr(task, "request_id", None),
        "task_type": task.task_type,
        "model_name": getattr(task, 'model_name', None),
        "action": task.action,
        "status": task.status,
        "progress": task.progress,
        "result_data": result_data,
        "result_url": result_url,
        "is_local_video": is_local_video,
        "storage_status": storage_status,
        "storage_policy": storage_policy,
        "result_source": result_source,
        "browser_local_storage": browser_local_storage,
        "playground_run_id": playground_run_id,
        "storage_backend": storage_backend,
        "object_key": object_key or inferred_object_key,
        "cache_last_status": (result_data or {}).get("cache_last_status") if isinstance(result_data, dict) else None,
        "cache_last_error": cache_last_error,
        "cache_retry_count": (result_data or {}).get("cache_retry_count") if isinstance(result_data, dict) else None,
        "result_expired_likely": result_expired_likely,
        "result_diagnostic": result_diagnostic,
        "error_message": task.error_message,
        "parent_task_id": task.parent_task_id,
        "upstream_task_id": getattr(task, 'upstream_task_id', None),
        "mj_task_id": task.mj_task_id,
        "mj_image_url": task.mj_image_url,
        "input_tokens": getattr(task, 'input_tokens', 0) or 0,
        "output_tokens": getattr(task, 'output_tokens', 0) or 0,
        "poll_failures": getattr(task, 'poll_failures', 0) or 0,
        "last_polled_at": serialize_shanghai_datetime(getattr(task, 'last_polled_at', None)),
        "last_poll_error": getattr(task, 'last_poll_error', None),
        "cost": task.cost,
        "charge": task.charge,
        "refund_amount": getattr(task, "refund_amount", 0.0) or 0.0,
        "refunded_at": serialize_shanghai_datetime(getattr(task, "refunded_at", None)),
        "created_at": serialize_shanghai_datetime(task.created_at),
        "started_at": serialize_shanghai_datetime(task.started_at),
        "completed_at": serialize_shanghai_datetime(task.completed_at),
    }
