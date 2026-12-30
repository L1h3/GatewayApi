from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.core.auth import get_current_user, is_super_admin
from app.database import get_db
from app.models.channel import Channel
from app.models.playground import PlaygroundArtifact, PlaygroundRun, PlaygroundSession
from app.models.task import AsyncTask
from app.models.usage import UsageLog
from app.models.user import User

router = APIRouter(prefix="/playground", tags=["测试广场"])

SESSION_TYPES = {"chat", "embedding", "image", "video", "audio", "tts", "rerank"}
RUN_STAT_FIELDS = {
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "billed_requests",
    "billed_seconds",
    "charge",
    "cost",
    "latency_ms",
}
DEFAULT_SESSION_TITLES = {
    "新会话",
    "新记录",
    "新对话",
    "新向量记录",
    "新图像记录",
    "新视频任务",
    "新音频记录",
    "新重排序记录",
}


class PlaygroundSessionCreate(BaseModel):
    type: str = Field(min_length=1, max_length=30)
    title: str | None = Field(default=None, max_length=200)
    default_model: str | None = Field(default=None, max_length=100)
    storage_summary: dict[str, Any] | None = None


class PlaygroundSessionUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    default_model: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=20)
    storage_summary: dict[str, Any] | None = None


class PlaygroundRunCreate(BaseModel):
    type: str | None = Field(default=None, max_length=30)
    prompt: str | None = None
    input_text: str | None = None
    output_text: str | None = None
    model: str | None = Field(default=None, max_length=100)
    config_json: dict[str, Any] | None = None
    status: str = Field(default="running", max_length=20)
    request_id: str | None = Field(default=None, max_length=64)
    task_id: str | None = Field(default=None, max_length=100)
    async_task_id: str | None = Field(default=None, max_length=36)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    billed_requests: int = 0
    billed_seconds: int = 0
    charge: float = 0.0
    cost: float | None = None
    latency_ms: int = 0
    error_message: str | None = None


class PlaygroundRunUpdate(BaseModel):
    prompt: str | None = None
    input_text: str | None = None
    output_text: str | None = None
    model: str | None = Field(default=None, max_length=100)
    config_json: dict[str, Any] | None = None
    status: str | None = Field(default=None, max_length=20)
    request_id: str | None = Field(default=None, max_length=64)
    task_id: str | None = Field(default=None, max_length=100)
    async_task_id: str | None = Field(default=None, max_length=36)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    billed_requests: int | None = None
    billed_seconds: int | None = None
    charge: float | None = None
    cost: float | None = None
    latency_ms: int | None = None
    error_message: str | None = None


class PlaygroundArtifactCreate(BaseModel):
    type: str = Field(min_length=1, max_length=30)
    storage_backend: str = Field(default="server", max_length=30)
    local_key: str | None = None
    object_key: str | None = None
    url: str | None = None
    mime_type: str | None = Field(default=None, max_length=120)
    size_bytes: int = 0
    sha256: str | None = Field(default=None, max_length=64)
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    metadata_json: dict[str, Any] | None = None


class PlaygroundArtifactUpdate(BaseModel):
    storage_backend: str | None = Field(default=None, max_length=30)
    local_key: str | None = None
    object_key: str | None = None
    url: str | None = None
    mime_type: str | None = Field(default=None, max_length=120)
    size_bytes: int | None = None
    sha256: str | None = Field(default=None, max_length=64)
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    metadata_json: dict[str, Any] | None = None


def _dump(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_unset=True)
    return model.dict(exclude_unset=True)


def _normalize_type(value: str | None) -> str:
    normalized = str(value or "chat").strip().lower()
    if normalized == "tts":
        return "audio"
    if normalized not in SESSION_TYPES:
        raise HTTPException(400, "不支持的测试广场类型")
    return normalized


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _serialize_session(session: PlaygroundSession, run_bounds: dict[str, Any] | None = None) -> dict[str, Any]:
    bounds = run_bounds or {}
    return {
        "id": session.id,
        "type": session.session_type,
        "title": session.title,
        "default_model": session.default_model,
        "status": session.status,
        "total_runs": session.total_runs or 0,
        "total_charge": session.total_charge or 0.0,
        "storage_summary": session.storage_summary or {},
        "first_run_at": _iso(bounds.get("first_run_at")),
        "last_run_at": _iso(bounds.get("last_run_at")),
        "created_at": _iso(session.created_at),
        "updated_at": _iso(session.updated_at),
    }


def _serialize_task_snapshot(task: AsyncTask | None) -> dict[str, Any]:
    if not task:
        return {}
    return {
        "task_status": task.status,
        "task_progress": task.progress or 0,
        "task_result_url": task.result_url,
        "task_result_data": task.result_data or {},
        "task_error_message": task.error_message,
        "task_completed_at": _iso(task.completed_at),
    }


def _serialize_run(
    run: PlaygroundRun,
    artifacts: list[PlaygroundArtifact] | None = None,
    task: AsyncTask | None = None,
    actual_channel_name: str | None = None,
) -> dict[str, Any]:
    data = {
        "id": run.id,
        "session_id": run.session_id,
        "type": run.run_type,
        "prompt": run.prompt,
        "input_text": run.input_text,
        "output_text": run.output_text,
        "model": run.model,
        "config_json": run.config_json or {},
        "status": run.status,
        "request_id": run.request_id,
        "task_id": run.task_id,
        "async_task_id": run.async_task_id,
        "usage_log_id": run.usage_log_id,
        "prompt_tokens": run.prompt_tokens or 0,
        "completion_tokens": run.completion_tokens or 0,
        "total_tokens": run.total_tokens or 0,
        "billed_requests": run.billed_requests or 0,
        "billed_seconds": run.billed_seconds or 0,
        "charge": run.charge or 0.0,
        "cost": run.cost,
        "latency_ms": run.latency_ms or 0,
        "error_message": run.error_message,
        "created_at": _iso(run.created_at),
        "completed_at": _iso(run.completed_at),
        "artifacts": [_serialize_artifact(item) for item in artifacts or []],
        **_serialize_task_snapshot(task),
    }
    if actual_channel_name is not None:
        data["actual_channel_name"] = actual_channel_name
    return data


def _serialize_artifact(artifact: PlaygroundArtifact) -> dict[str, Any]:
    return {
        "id": artifact.id,
        "session_id": artifact.session_id,
        "run_id": artifact.run_id,
        "type": artifact.artifact_type,
        "storage_backend": artifact.storage_backend,
        "local_key": artifact.local_key,
        "object_key": artifact.object_key,
        "url": artifact.url,
        "mime_type": artifact.mime_type,
        "size_bytes": artifact.size_bytes or 0,
        "sha256": artifact.sha256,
        "width": artifact.width,
        "height": artifact.height,
        "duration_seconds": artifact.duration_seconds,
        "metadata_json": artifact.metadata_json or {},
        "created_at": _iso(artifact.created_at),
    }


def _is_default_session_title(title: str | None) -> bool:
    return not str(title or "").strip() or str(title or "").strip() in DEFAULT_SESSION_TITLES


def _make_session_title(text: str | None) -> str:
    value = " ".join(str(text or "").split())
    if not value:
        return "新会话"
    return value[:36] + ("..." if len(value) > 36 else "")


async def _session_or_404(db: AsyncSession, session_id: str, user: User) -> PlaygroundSession:
    result = await db.execute(
        select(PlaygroundSession).where(
            PlaygroundSession.id == session_id,
            PlaygroundSession.user_id == user.id,
            PlaygroundSession.deleted_at.is_(None),
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(404, "测试广场会话不存在")
    return session


async def _run_or_404(db: AsyncSession, run_id: str, user: User) -> PlaygroundRun:
    result = await db.execute(
        select(PlaygroundRun).where(
            PlaygroundRun.id == run_id,
            PlaygroundRun.user_id == user.id,
            PlaygroundRun.deleted_at.is_(None),
        )
    )
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(404, "测试广场记录不存在")
    return run


async def _artifact_or_404(db: AsyncSession, artifact_id: str, user: User) -> PlaygroundArtifact:
    result = await db.execute(
        select(PlaygroundArtifact).where(
            PlaygroundArtifact.id == artifact_id,
            PlaygroundArtifact.user_id == user.id,
            PlaygroundArtifact.deleted_at.is_(None),
        )
    )
    artifact = result.scalar_one_or_none()
    if not artifact:
        raise HTTPException(404, "测试广场资源不存在")
    return artifact


async def _find_usage_log(db: AsyncSession, user: User, request_id: str | None) -> UsageLog | None:
    if not request_id:
        return None
    result = await db.execute(
        select(UsageLog)
        .where(
            UsageLog.request_id == request_id,
            UsageLog.user_id == user.id,
        )
        .order_by(UsageLog.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _run_bounds_by_session(db: AsyncSession, session_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not session_ids:
        return {}
    result = await db.execute(
        select(
            PlaygroundRun.session_id,
            func.min(PlaygroundRun.created_at),
            func.max(PlaygroundRun.created_at),
        )
        .where(
            PlaygroundRun.session_id.in_(session_ids),
            PlaygroundRun.deleted_at.is_(None),
        )
        .group_by(PlaygroundRun.session_id)
    )
    return {
        session_id: {
            "first_run_at": first_run_at,
            "last_run_at": last_run_at,
        }
        for session_id, first_run_at, last_run_at in result.all()
    }


def _apply_usage_log(run: PlaygroundRun, usage_log: UsageLog | None) -> None:
    if not usage_log:
        return
    run.usage_log_id = usage_log.id
    run.prompt_tokens = usage_log.prompt_tokens or 0
    run.completion_tokens = usage_log.completion_tokens or 0
    run.total_tokens = usage_log.total_tokens or 0
    run.billed_requests = usage_log.billed_requests or 0
    run.billed_seconds = usage_log.billed_seconds or 0
    run.charge = usage_log.charge or 0.0
    run.cost = usage_log.cost
    run.latency_ms = usage_log.latency_ms or run.latency_ms or 0


async def _recalculate_session(db: AsyncSession, session: PlaygroundSession) -> None:
    result = await db.execute(
        select(
            func.count(PlaygroundRun.id),
            func.coalesce(func.sum(PlaygroundRun.charge), 0.0),
        ).where(
            PlaygroundRun.session_id == session.id,
            PlaygroundRun.deleted_at.is_(None),
        )
    )
    total_runs, total_charge = result.one()
    session.total_runs = int(total_runs or 0)
    session.total_charge = float(total_charge or 0.0)
    session.updated_at = now_shanghai()


async def _recalculate_storage_summary(db: AsyncSession, session: PlaygroundSession) -> None:
    if session.session_type not in {"image", "video"}:
        return
    result = await db.execute(
        select(PlaygroundArtifact.storage_backend, func.count(PlaygroundArtifact.id))
        .where(
            PlaygroundArtifact.session_id == session.id,
            PlaygroundArtifact.deleted_at.is_(None),
        )
        .group_by(PlaygroundArtifact.storage_backend)
    )
    local_count = 0
    external_count = 0
    for backend, count in result.all():
        if backend == "browser_indexeddb":
            local_count += int(count or 0)
        else:
            external_count += int(count or 0)
    session.storage_summary = {
        **(session.storage_summary or {}),
        "policy": "browser_local",
        "local_count": local_count,
        "external_count": external_count,
    }
    session.updated_at = now_shanghai()


def _apply_run_update(run: PlaygroundRun, payload: dict[str, Any]) -> None:
    for key in (
        "prompt",
        "input_text",
        "output_text",
        "model",
        "config_json",
        "status",
        "request_id",
        "task_id",
        "async_task_id",
        "error_message",
    ):
        if key in payload:
            setattr(run, key, payload[key])
    for key in RUN_STAT_FIELDS:
        if key in payload and payload[key] is not None:
            setattr(run, key, payload[key])
    if run.status in {"success", "failed", "cancelled"} and not run.completed_at:
        run.completed_at = now_shanghai()


@router.get("/sessions")
async def list_sessions(
    type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(PlaygroundSession).where(
        PlaygroundSession.user_id == user.id,
        PlaygroundSession.deleted_at.is_(None),
    )
    count_query = select(func.count(PlaygroundSession.id)).where(
        PlaygroundSession.user_id == user.id,
        PlaygroundSession.deleted_at.is_(None),
    )
    if type:
        session_type = _normalize_type(type)
        query = query.where(PlaygroundSession.session_type == session_type)
        count_query = count_query.where(PlaygroundSession.session_type == session_type)

    last_run_subquery = (
        select(
            PlaygroundRun.session_id.label("session_id"),
            func.max(PlaygroundRun.created_at).label("last_run_at"),
        )
        .where(PlaygroundRun.deleted_at.is_(None))
        .group_by(PlaygroundRun.session_id)
        .subquery()
    )
    query = query.outerjoin(last_run_subquery, last_run_subquery.c.session_id == PlaygroundSession.id)
    total = (await db.execute(count_query)).scalar_one()
    result = await db.execute(
        query.order_by(
            func.coalesce(last_run_subquery.c.last_run_at, PlaygroundSession.created_at).desc(),
            PlaygroundSession.created_at.desc(),
            PlaygroundSession.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )
    sessions = result.scalars().all()
    run_bounds = await _run_bounds_by_session(db, [session.id for session in sessions])
    return {
        "sessions": [_serialize_session(session, run_bounds.get(session.id)) for session in sessions],
        "total": int(total or 0),
    }


@router.post("/sessions")
async def create_session(
    payload: PlaygroundSessionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session_type = _normalize_type(payload.type)
    title = (payload.title or "").strip() or "新会话"
    session = PlaygroundSession(
        user_id=user.id,
        org_id=user.org_id,
        session_type=session_type,
        title=title[:200],
        default_model=payload.default_model,
        storage_summary=payload.storage_summary or {},
    )
    db.add(session)
    await db.flush()
    return _serialize_session(session)


@router.get("/sessions/summary")
async def session_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(
            PlaygroundSession.session_type,
            func.count(PlaygroundSession.id),
            func.coalesce(func.sum(PlaygroundSession.total_runs), 0),
        )
        .where(
            PlaygroundSession.user_id == user.id,
            PlaygroundSession.deleted_at.is_(None),
        )
        .group_by(PlaygroundSession.session_type)
    )
    items = []
    by_type = {}
    for session_type, session_count, run_count in result.all():
        item = {
            "type": session_type,
            "session_count": int(session_count or 0),
            "run_count": int(run_count or 0),
        }
        items.append(item)
        by_type[session_type] = item
    return {"types": items, "by_type": by_type}


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _session_or_404(db, session_id, user)
    runs_result = await db.execute(
        select(PlaygroundRun)
        .where(PlaygroundRun.session_id == session.id, PlaygroundRun.deleted_at.is_(None))
        .order_by(PlaygroundRun.created_at.asc())
    )
    runs = runs_result.scalars().all()
    artifacts_result = await db.execute(
        select(PlaygroundArtifact)
        .where(PlaygroundArtifact.session_id == session.id, PlaygroundArtifact.deleted_at.is_(None))
        .order_by(PlaygroundArtifact.created_at.asc())
    )
    artifacts_by_run: dict[str, list[PlaygroundArtifact]] = {}
    for artifact in artifacts_result.scalars().all():
        artifacts_by_run.setdefault(artifact.run_id, []).append(artifact)

    task_ids = {
        value
        for run in runs
        for value in (run.async_task_id, run.task_id)
        if value
    }
    request_ids = {run.request_id for run in runs if run.request_id}
    tasks_by_id: dict[str, AsyncTask] = {}
    if task_ids:
        tasks_query = select(AsyncTask).where(AsyncTask.id.in_(task_ids))
        if not is_super_admin(user):
            tasks_query = tasks_query.where(AsyncTask.user_id == user.id)
        tasks_result = await db.execute(tasks_query)
        tasks_by_id = {task.id: task for task in tasks_result.scalars().all()}

    usage_channel_ids_by_request_id: dict[str, str] = {}
    if is_super_admin(user) and request_ids:
        usage_result = await db.execute(
            select(UsageLog.request_id, UsageLog.channel_id)
            .where(
                UsageLog.request_id.in_(request_ids),
                UsageLog.user_id == user.id,
                UsageLog.channel_id.is_not(None),
            )
            .order_by(UsageLog.created_at.desc())
        )
        for request_id, channel_id in usage_result.all():
            usage_channel_ids_by_request_id.setdefault(request_id, channel_id)

    channel_names_by_id: dict[str, str] = {}
    if is_super_admin(user):
        channel_ids = {
            channel_id
            for channel_id in (
                *(task.channel_id for task in tasks_by_id.values()),
                *usage_channel_ids_by_request_id.values(),
            )
            if channel_id
        }
        if channel_ids:
            channels_result = await db.execute(
                select(Channel.id, Channel.name).where(Channel.id.in_(channel_ids))
            )
            channel_names_by_id = dict(channels_result.all())

    first_run_at = runs[0].created_at if runs else None
    last_run_at = runs[-1].created_at if runs else None

    def serialize_session_run(run: PlaygroundRun) -> dict[str, Any]:
        task = tasks_by_id.get(run.async_task_id or "") or tasks_by_id.get(run.task_id or "")
        channel_id = task.channel_id if task else usage_channel_ids_by_request_id.get(run.request_id or "")
        actual_channel_name = (
            channel_names_by_id.get(channel_id)
            if channel_id and is_super_admin(user)
            else None
        )
        return _serialize_run(
            run,
            artifacts_by_run.get(run.id, []),
            task,
            actual_channel_name,
        )

    return {
        **_serialize_session(session, {"first_run_at": first_run_at, "last_run_at": last_run_at}),
        "runs": [serialize_session_run(run) for run in runs],
    }


@router.patch("/sessions/{session_id}")
async def update_session(
    session_id: str,
    payload: PlaygroundSessionUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _session_or_404(db, session_id, user)
    data = _dump(payload)
    for key in ("title", "default_model", "status", "storage_summary"):
        if key in data:
            value = data[key]
            if key == "title" and value is not None:
                value = str(value).strip()[:200] or session.title
            setattr(session, key, value)
    session.updated_at = now_shanghai()
    await db.flush()
    return _serialize_session(session)


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _session_or_404(db, session_id, user)
    deleted_at = now_shanghai()
    session.deleted_at = deleted_at
    session.status = "deleted"
    runs_result = await db.execute(
        select(PlaygroundRun).where(PlaygroundRun.session_id == session.id, PlaygroundRun.deleted_at.is_(None))
    )
    for run in runs_result.scalars().all():
        run.deleted_at = deleted_at
    artifacts_result = await db.execute(
        select(PlaygroundArtifact).where(PlaygroundArtifact.session_id == session.id, PlaygroundArtifact.deleted_at.is_(None))
    )
    for artifact in artifacts_result.scalars().all():
        artifact.deleted_at = deleted_at
    return {"ok": True}


@router.post("/sessions/{session_id}/runs")
async def create_run(
    session_id: str,
    payload: PlaygroundRunCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _session_or_404(db, session_id, user)
    run_type = _normalize_type(payload.type or session.session_type)
    run = PlaygroundRun(
        session_id=session.id,
        user_id=user.id,
        org_id=user.org_id,
        run_type=run_type,
        prompt=payload.prompt,
        input_text=payload.input_text,
        output_text=payload.output_text,
        model=payload.model or session.default_model,
        config_json=payload.config_json or {},
        status=payload.status,
        request_id=payload.request_id,
        task_id=payload.task_id,
        async_task_id=payload.async_task_id,
        prompt_tokens=payload.prompt_tokens,
        completion_tokens=payload.completion_tokens,
        total_tokens=payload.total_tokens,
        billed_requests=payload.billed_requests,
        billed_seconds=payload.billed_seconds,
        charge=payload.charge,
        cost=payload.cost,
        latency_ms=payload.latency_ms,
        error_message=payload.error_message,
    )
    _apply_usage_log(run, await _find_usage_log(db, user, run.request_id))
    if run.status in {"success", "failed", "cancelled"}:
        run.completed_at = now_shanghai()
    db.add(run)
    if _is_default_session_title(session.title) and (payload.prompt or payload.input_text):
        session.title = _make_session_title(payload.prompt or payload.input_text)
    if payload.model and not session.default_model:
        session.default_model = payload.model
    await db.flush()
    await _recalculate_session(db, session)
    return _serialize_run(run)


@router.patch("/runs/{run_id}")
async def update_run(
    run_id: str,
    payload: PlaygroundRunUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    run = await _run_or_404(db, run_id, user)
    data = _dump(payload)
    _apply_run_update(run, data)
    if run.request_id:
        # UsageLog is the billing source of truth; frontend updates can carry a
        # temporary zero while async media tasks are still settling.
        _apply_usage_log(run, await _find_usage_log(db, user, run.request_id))
    session = await _session_or_404(db, run.session_id, user)
    if _is_default_session_title(session.title) and (run.prompt or run.input_text):
        session.title = _make_session_title(run.prompt or run.input_text)
    await _recalculate_session(db, session)
    await db.flush()
    return _serialize_run(run)


@router.delete("/runs/{run_id}")
async def delete_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    run = await _run_or_404(db, run_id, user)
    deleted_at = now_shanghai()
    run.deleted_at = deleted_at
    artifacts_result = await db.execute(
        select(PlaygroundArtifact).where(PlaygroundArtifact.run_id == run.id, PlaygroundArtifact.deleted_at.is_(None))
    )
    for artifact in artifacts_result.scalars().all():
        artifact.deleted_at = deleted_at
    session = await _session_or_404(db, run.session_id, user)
    await _recalculate_session(db, session)
    return {"ok": True}


@router.post("/runs/{run_id}/artifacts")
async def create_artifact(
    run_id: str,
    payload: PlaygroundArtifactCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    run = await _run_or_404(db, run_id, user)
    artifact_type = _normalize_type(payload.type) if payload.type in SESSION_TYPES else payload.type
    artifact = None
    if payload.local_key:
        existing = await db.execute(
            select(PlaygroundArtifact).where(
                PlaygroundArtifact.run_id == run.id,
                PlaygroundArtifact.artifact_type == artifact_type,
                PlaygroundArtifact.local_key == payload.local_key,
                PlaygroundArtifact.deleted_at.is_(None),
            )
        )
        artifact = existing.scalar_one_or_none()
    if artifact:
        artifact.storage_backend = payload.storage_backend
        artifact.object_key = payload.object_key
        artifact.url = payload.url
        artifact.mime_type = payload.mime_type
        artifact.size_bytes = payload.size_bytes
        artifact.sha256 = payload.sha256
        artifact.width = payload.width
        artifact.height = payload.height
        artifact.duration_seconds = payload.duration_seconds
        artifact.metadata_json = payload.metadata_json or {}
    else:
        artifact = PlaygroundArtifact(
            session_id=run.session_id,
            run_id=run.id,
            user_id=user.id,
            org_id=user.org_id,
            artifact_type=artifact_type,
            storage_backend=payload.storage_backend,
            local_key=payload.local_key,
            object_key=payload.object_key,
            url=payload.url,
            mime_type=payload.mime_type,
            size_bytes=payload.size_bytes,
            sha256=payload.sha256,
            width=payload.width,
            height=payload.height,
            duration_seconds=payload.duration_seconds,
            metadata_json=payload.metadata_json or {},
        )
        db.add(artifact)
    session = await _session_or_404(db, run.session_id, user)
    await _recalculate_storage_summary(db, session)
    await db.flush()
    return _serialize_artifact(artifact)


@router.patch("/artifacts/{artifact_id}")
async def update_artifact(
    artifact_id: str,
    payload: PlaygroundArtifactUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    artifact = await _artifact_or_404(db, artifact_id, user)
    for key, value in _dump(payload).items():
        setattr(artifact, key, value)
    session = await _session_or_404(db, artifact.session_id, user)
    await _recalculate_storage_summary(db, session)
    await db.flush()
    return _serialize_artifact(artifact)


@router.delete("/artifacts/{artifact_id}")
async def delete_artifact(
    artifact_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    artifact = await _artifact_or_404(db, artifact_id, user)
    artifact.deleted_at = now_shanghai()
    session = await _session_or_404(db, artifact.session_id, user)
    await _recalculate_storage_summary(db, session)
    return {"ok": True}
