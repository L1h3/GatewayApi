"""异步任务 API — 提交 / 查询 / 取消"""

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.rate_limiter import check_rate_limit
from app.core.task_service import create_task, get_task, list_tasks, cancel_task, public_task_to_dict
from app.models.api_key import ApiKey

router = APIRouter(tags=["异步任务"])


class TaskSubmitRequest(BaseModel):
    task_type: str  # midjourney/video/image_edit
    action: str = "imagine"
    prompt: str | None = None
    params: dict | None = None
    parent_task_id: str | None = None
    idempotency_key: str | None = None


@router.post("/tasks/submit")
async def submit_task(
    data: TaskSubmitRequest,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """提交异步任务"""
    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit)
    if not allowed:
        raise HTTPException(429, "请求过于频繁")

    request_body = json.dumps({"prompt": data.prompt, "params": data.params}, ensure_ascii=False)

    task = await create_task(
        db=db,
        task_type=data.task_type,
        user_id=api_key.user_id,
        api_key_id=api_key.id,
        request_body=request_body,
        action=data.action,
        parent_task_id=data.parent_task_id,
        idempotency_key=data.idempotency_key,
    )

    return {"task": public_task_to_dict(task)}


@router.get("/tasks/{task_id}")
async def get_task_status(
    task_id: str,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """查询任务状态"""
    task = await get_task(db, task_id, user_id=api_key.user_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return {"task": public_task_to_dict(task)}


@router.get("/tasks")
async def list_my_tasks(
    task_type: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """列出我的任务"""
    tasks = await list_tasks(
        db, user_id=api_key.user_id, task_type=task_type,
        status=status, limit=min(limit, 100), offset=offset,
    )
    return {"tasks": [public_task_to_dict(t) for t in tasks]}


@router.post("/tasks/{task_id}/cancel")
async def cancel_my_task(
    task_id: str,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """取消任务"""
    task = await get_task(db, task_id, user_id=api_key.user_id)
    upstream_accepted = bool(task and task.upstream_task_id and task.status in ("pending", "running"))
    ok = await cancel_task(db, task_id, api_key.user_id)
    if not ok:
        raise HTTPException(400, "任务无法取消(不存在或已完成)")
    if upstream_accepted:
        return {
            "message": "已取消跟踪；上游已受理该任务，取消后不会自动退款，实际扣费以供应商结算为准",
            "accepted_upstream": True,
        }
    return {"message": "已取消", "accepted_upstream": False}
