import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_key import ApiKey
from app.models.task import AsyncTask
from app.models.task_error_log import TaskErrorLog
from app.config import now_shanghai


async def create_task_error_log(
    db: AsyncSession,
    *,
    task: AsyncTask,
    stage: str,
    error_message: str,
    error_code: str | None = None,
    detail: dict | str | None = None,
) -> TaskErrorLog:
    org_id = None
    if task.api_key_id:
        api_key = (await db.execute(select(ApiKey).where(ApiKey.id == task.api_key_id))).scalar_one_or_none()
        org_id = getattr(api_key, "org_id", None) if api_key else None

    detail_json = None
    if isinstance(detail, dict):
        detail_json = json.dumps(detail, ensure_ascii=False)
    elif detail:
        detail_json = str(detail)

    log = TaskErrorLog(
        id=str(uuid.uuid4()),
        task_id=task.id,
        request_id=getattr(task, "request_id", None),
        user_id=task.user_id,
        org_id=org_id,
        api_key_id=task.api_key_id,
        channel_id=task.channel_id,
        task_type=task.task_type,
        model_name=task.model_name,
        stage=stage,
        error_code=error_code,
        error_message=error_message[:2000],
        detail_json=detail_json,
        created_at=now_shanghai(),
    )
    db.add(log)
    await db.flush()
    return log


async def create_task_error_log_if_missing(
    db: AsyncSession,
    *,
    task: AsyncTask,
    stage: str,
    error_message: str,
    error_code: str | None = None,
    detail: dict | str | None = None,
) -> TaskErrorLog | None:
    existing = (
        await db.execute(
            select(TaskErrorLog).where(
                TaskErrorLog.task_id == task.id,
                TaskErrorLog.stage == stage,
                TaskErrorLog.error_message == error_message[:2000],
            )
        )
    ).scalar_one_or_none()
    if existing:
        return existing
    return await create_task_error_log(
        db,
        task=task,
        stage=stage,
        error_message=error_message,
        error_code=error_code,
        detail=detail,
    )
