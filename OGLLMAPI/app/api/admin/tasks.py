from pathlib import PurePosixPath
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import get_current_user, is_super_admin, is_org_admin
from app.core.task_service import cancel_task, task_to_dict
from app.models.channel import Channel
from app.models.organization import Organization
from app.models.task import AsyncTask
from app.models.user import User

router = APIRouter(prefix="/tasks", tags=["任务中心"])
VIDEO_PROXY_TIMEOUT = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)


def _apply_task_permission_filter(query, user: User, *, user_joined: bool = False):
    if is_super_admin(user):
        return query
    if is_org_admin(user) and user.org_id:
        if not user_joined:
            query = query.join(User, AsyncTask.user_id == User.id)
        return query.where(User.org_id == user.org_id)
    return query.where(AsyncTask.user_id == user.id)


def _admin_task_to_dict(
    task: AsyncTask,
    username: str | None,
    user_email: str | None,
    user_role: str | None,
    org_id: str | None,
    org_name: str | None,
    actual_channel_name: str | None = None,
    *,
    include_actual_channel: bool = False,
    include_internal_fields: bool = False,
) -> dict:
    data = task_to_dict(task)
    if not include_internal_fields:
        for key in (
            "cost",
            "upstream_task_id",
            "last_poll_error",
            "last_polled_at",
            "poll_failures",
            "cache_last_error",
            "cache_last_status",
            "cache_retry_count",
            "storage_backend",
            "object_key",
            "result_data",
        ):
            data.pop(key, None)
    data.update({
        "user_id": task.user_id,
        "username": username or "",
        "user_email": user_email or "",
        "user_role": user_role or "",
        "org_id": org_id or "",
        "org_name": org_name or "",
    })
    if include_actual_channel:
        data["actual_channel_name"] = actual_channel_name
    return data


async def _get_task_for_user(db: AsyncSession, task_id: str, user: User) -> AsyncTask | None:
    query = select(AsyncTask).where(AsyncTask.id == task_id)
    query = _apply_task_permission_filter(query, user)
    result = await db.execute(query)
    return result.scalar_one_or_none()


@router.get("")
async def list_admin_tasks(
    task_type: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    base_query = select(
        AsyncTask,
        User.username,
        User.email,
        User.role,
        User.org_id,
        Organization.name.label("org_name"),
        Channel.name.label("actual_channel_name"),
    ).outerjoin(
        User, AsyncTask.user_id == User.id
    ).outerjoin(
        Organization, User.org_id == Organization.id
    ).outerjoin(
        Channel, AsyncTask.channel_id == Channel.id
    )
    base_query = _apply_task_permission_filter(base_query, user, user_joined=True)
    if task_type:
        base_query = base_query.where(AsyncTask.task_type == task_type)
    if status:
        base_query = base_query.where(AsyncTask.status == status)

    count_query = select(func.count()).select_from(base_query.order_by(None).subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = base_query.order_by(AsyncTask.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(query)
    include_actual_channel = is_super_admin(user)
    include_internal_fields = is_super_admin(user)
    return {
        "tasks": [
            _admin_task_to_dict(
                *row,
                include_actual_channel=include_actual_channel,
                include_internal_fields=include_internal_fields,
            )
            for row in result.all()
        ],
        "total": total,
    }


@router.post("/{task_id}/cancel")
async def cancel_admin_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await _get_task_for_user(db, task_id, user)
    if not task:
        raise HTTPException(404, "任务不存在")

    upstream_accepted = bool(task.upstream_task_id and task.status in ("pending", "running"))
    ok = await cancel_task(db, task_id, task.user_id)
    if not ok:
        raise HTTPException(400, "任务无法取消(不存在或已完成)")
    if upstream_accepted:
        return {
            "message": "已取消跟踪；上游已受理该任务，取消后不会自动退款，实际扣费以供应商结算为准",
            "accepted_upstream": True,
        }
    return {"message": "已取消", "accepted_upstream": False}


@router.get("/{task_id}")
async def get_admin_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(
        AsyncTask,
        User.username,
        User.email,
        User.role,
        User.org_id,
        Organization.name.label("org_name"),
        Channel.name.label("actual_channel_name"),
    ).outerjoin(
        User, AsyncTask.user_id == User.id
    ).outerjoin(
        Organization, User.org_id == Organization.id
    ).outerjoin(
        Channel, AsyncTask.channel_id == Channel.id
    ).where(AsyncTask.id == task_id)
    query = _apply_task_permission_filter(query, user, user_joined=True)
    result = await db.execute(query)
    row = result.one_or_none()
    if not row:
        raise HTTPException(404, "任务不存在")

    include_actual_channel = is_super_admin(user)
    include_internal_fields = is_super_admin(user)
    return _admin_task_to_dict(
        *row,
        include_actual_channel=include_actual_channel,
        include_internal_fields=include_internal_fields,
    )


@router.get("/{task_id}/browser-local-video")
async def proxy_browser_local_video(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await _get_task_for_user(db, task_id, user)
    if not task:
        raise HTTPException(404, "任务不存在")

    data = task_to_dict(task)
    if task.task_type != "video" or task.status != "success" or not task.result_url:
        raise HTTPException(400, "当前任务没有可保存的视频结果")
    if not data.get("browser_local_storage"):
        raise HTTPException(400, "当前任务不是浏览器本地存储模式")

    parsed = urlparse(task.result_url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(400, "当前视频结果不需要代理保存")

    client = httpx.AsyncClient(follow_redirects=True, timeout=VIDEO_PROXY_TIMEOUT)
    try:
        request = client.build_request("GET", task.result_url)
        response = await client.send(request, stream=True)
    except Exception as exc:
        await client.aclose()
        raise HTTPException(502, f"读取上游视频失败: {str(exc)[:120]}") from exc

    if response.status_code >= 400:
        await response.aclose()
        await client.aclose()
        raise HTTPException(502, f"读取上游视频失败: HTTP {response.status_code}")

    content_type = response.headers.get("content-type") or "video/mp4"
    filename = PurePosixPath(parsed.path).name or f"{task.id}.mp4"
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    }
    content_length = response.headers.get("content-length")
    if content_length:
        headers["Content-Length"] = content_length

    async def stream_body():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    return StreamingResponse(stream_body(), media_type=content_type, headers=headers)


@router.get("/{task_id}/browser-local-video")
async def proxy_browser_local_video(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await _get_task_for_user(db, task_id, user)
    if not task:
        raise HTTPException(404, "任务不存在")

    data = task_to_dict(task)
    if task.task_type != "video" or task.status != "success" or not task.result_url:
        raise HTTPException(400, "当前任务没有可保存的视频结果")
    if not data.get("browser_local_storage"):
        raise HTTPException(400, "当前任务不是浏览器本地存储模式")

    parsed = urlparse(task.result_url)
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(400, "当前视频结果不需要代理保存")

    client = httpx.AsyncClient(follow_redirects=True, timeout=VIDEO_PROXY_TIMEOUT)
    try:
        request = client.build_request("GET", task.result_url)
        response = await client.send(request, stream=True)
    except Exception as exc:
        await client.aclose()
        raise HTTPException(502, f"读取上游视频失败: {str(exc)[:120]}") from exc

    if response.status_code >= 400:
        await response.aclose()
        await client.aclose()
        raise HTTPException(502, f"读取上游视频失败: HTTP {response.status_code}")

    content_type = response.headers.get("content-type") or "video/mp4"
    filename = PurePosixPath(parsed.path).name or f"{task.id}.mp4"
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    }
    content_length = response.headers.get("content-length")
    if content_length:
        headers["Content-Length"] = content_length

    async def stream_body():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    return StreamingResponse(stream_body(), media_type=content_type, headers=headers)


@router.delete("/{task_id}")
async def delete_admin_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = await _get_task_for_user(db, task_id, user)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.status in ("pending", "running"):
        raise HTTPException(400, "进行中的任务不能删除，请先取消任务")

    await db.delete(task)
    await db.commit()
    return {"message": "已删除"}
