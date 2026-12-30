"""Midjourney 代理 API

通过 midjourney-proxy 服务转发请求，
支持 imagine / upscale / variation / describe / blend。
"""

import json
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.rate_limiter import check_rate_limit
from app.core.task_service import create_task, update_task_status, get_task, task_to_dict
from app.models.api_key import ApiKey
from app.core.cache import config_cache
from app.core.user_errors import concise_model_error

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mj", tags=["Midjourney"])


class MjImagineRequest(BaseModel):
    prompt: str
    params: dict | None = None  # 额外参数如 aspect ratio, stylize 等

class MjActionRequest(BaseModel):
    task_id: str
    action: str  # upscale/variation/reroll
    index: int | None = None  # U1-U4, V1-V4


async def _get_mj_config() -> dict:
    """获取 MJ 代理配置"""
    cached = config_cache.get("mj_config")
    if cached:
        return cached

    from app.database import async_session
    from sqlalchemy import select
    from app.models.config import SystemConfig

    async with async_session() as db:
        result = await db.execute(
            select(SystemConfig).where(SystemConfig.key.in_(["mj_proxy_url", "mj_proxy_key"]))
        )
        cfg = {r.key: r.value for r in result.scalars().all()}
        config_cache.set("mj_config", cfg, ttl=300)
        return cfg


async def _mj_request(method: str, path: str, body: dict | None = None) -> dict:
    """向 MJ 代理发请求"""
    config = await _get_mj_config()
    base_url = config.get("mj_proxy_url", "").rstrip("/")
    api_key = config.get("mj_proxy_key", "")

    if not base_url:
        raise HTTPException(503, "Midjourney 代理未配置")

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["mj-api-secret"] = api_key

    from app.core.http_pool import get_client
    client = await get_client(base_url)

    if method == "POST":
        resp = await client.post(f"{base_url}{path}", headers=headers, json=body, timeout=60)
    else:
        resp = await client.get(f"{base_url}{path}", headers=headers, timeout=30)

    resp.raise_for_status()
    return resp.json()


@router.post("/imagine")
async def mj_imagine(
    data: MjImagineRequest,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """提交 Midjourney imagine 任务"""
    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit)
    if not allowed:
        raise HTTPException(429, "请求过于频繁")

    # 创建内部任务
    task = await create_task(
        db=db, task_type="midjourney", user_id=api_key.user_id,
        api_key_id=api_key.id, request_body=json.dumps({"prompt": data.prompt, "params": data.params}),
        action="imagine",
    )

    # 提交给 MJ 代理
    try:
        mj_body = {"prompt": data.prompt}
        if data.params:
            mj_body.update(data.params)

        result = await _mj_request("POST", "/mj/submit/imagine", mj_body)
        mj_task_id = result.get("result")

        await update_task_status(db, task.id, "running", progress=10)
        # 更新 MJ 任务 ID
        from sqlalchemy import update as sa_update
        from app.models.task import AsyncTask
        await db.execute(
            sa_update(AsyncTask).where(AsyncTask.id == task.id).values(mj_task_id=mj_task_id)
        )

        return {"task": task_to_dict(task), "mj_task_id": mj_task_id}
    except HTTPException:
        raise
    except Exception as e:
        public_error = concise_model_error(e, "MJ 代理请求失败")
        await update_task_status(db, task.id, "failed", error_message=public_error)
        raise HTTPException(502, f"MJ 代理请求失败：{public_error}")


@router.post("/action")
async def mj_action(
    data: MjActionRequest,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Midjourney 操作 (upscale/variation/reroll)"""
    parent = await get_task(db, data.task_id, api_key.user_id)
    if not parent:
        raise HTTPException(404, "原始任务不存在")
    if not parent.mj_task_id:
        raise HTTPException(400, "原始任务无 MJ 任务 ID")

    task = await create_task(
        db=db, task_type="midjourney", user_id=api_key.user_id,
        api_key_id=api_key.id, action=data.action,
        parent_task_id=data.task_id,
    )

    try:
        mj_body = {
            "taskId": parent.mj_task_id,
            "action": data.action.upper(),
        }
        if data.index is not None:
            mj_body["index"] = data.index

        endpoint = "/mj/submit/action" if data.action != "reroll" else "/mj/submit/action"
        result = await _mj_request("POST", endpoint, mj_body)
        mj_task_id = result.get("result")

        await update_task_status(db, task.id, "running", progress=10)
        from sqlalchemy import update as sa_update
        from app.models.task import AsyncTask
        await db.execute(
            sa_update(AsyncTask).where(AsyncTask.id == task.id).values(mj_task_id=mj_task_id)
        )

        return {"task": task_to_dict(task), "mj_task_id": mj_task_id}
    except HTTPException:
        raise
    except Exception as e:
        public_error = concise_model_error(e, "MJ 操作失败")
        await update_task_status(db, task.id, "failed", error_message=public_error)
        raise HTTPException(502, f"MJ 操作失败：{public_error}")


@router.get("/task/{task_id}")
async def mj_task_status(
    task_id: str,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """查询 MJ 任务状态(同步从 MJ 代理获取最新状态)"""
    task = await get_task(db, task_id, api_key.user_id)
    if not task:
        raise HTTPException(404, "任务不存在")

    # 如果任务还在进行中，从 MJ 代理获取最新状态
    if task.status in ("pending", "running") and task.mj_task_id:
        try:
            mj_status = await _mj_request("GET", f"/mj/task/{task.mj_task_id}/fetch")
            status_map = {"SUCCESS": "success", "FAILURE": "failed", "IN_PROGRESS": "running", "SUBMITTED": "running"}
            new_status = status_map.get(mj_status.get("status"), task.status)
            progress = mj_status.get("progress", "0").rstrip("%")

            update_kwargs = {}
            if mj_status.get("imageUrl"):
                from sqlalchemy import update as sa_update
                from app.models.task import AsyncTask
                await db.execute(
                    sa_update(AsyncTask).where(AsyncTask.id == task.id).values(mj_image_url=mj_status["imageUrl"])
                )

            if new_status != task.status or progress:
                await update_task_status(
                    db, task.id, new_status,
                    progress=int(progress) if progress.isdigit() else task.progress,
                    result_url=mj_status.get("imageUrl"),
                    error_message=mj_status.get("failReason"),
                )
                # 重新获取
                task = await get_task(db, task_id, api_key.user_id)
        except Exception as e:
            logger.warning(f"Failed to fetch MJ status: {e}")

    return {"task": task_to_dict(task)}
