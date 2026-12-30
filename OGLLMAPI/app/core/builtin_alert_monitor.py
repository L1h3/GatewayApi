"""Built-in alert monitors for platform health signals.

These monitors convert existing runtime facts into AlertEvent rows. They keep
the alert center backed by real task, notification, and worker/scheduler data
without requiring admins to create custom rules for platform-owned checks.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings, now_shanghai
from app.core.alert_events import resolve_missing_active_events, upsert_alert_event
from app.core.alerts import send_alert
from app.core.media_task_limits import ACTIVE_MEDIA_STATUSES, MEDIA_TASK_TYPES
from app.core.runtime_config import get_runtime_int_config
from app.models.alerting import AlertEvent, AlertNotification
from app.models.config import SystemConfig
from app.models.task import AsyncTask

TASK_FAILURE_WINDOW_MINUTES = 15
TASK_FAILURE_THRESHOLD = 3
TASK_POLL_FAILURE_THRESHOLD = 3
WEBHOOK_FAILURE_WINDOW_MINUTES = 15
WEBHOOK_FAILURE_THRESHOLD = 3
HEARTBEAT_STALE_SECONDS = 180

HEARTBEAT_CONFIG_KEYS = {
    "scheduler": "alert_monitor_heartbeat_scheduler",
    "worker": "alert_monitor_heartbeat_worker",
}
HEARTBEAT_LABELS = {
    "scheduler": "调度器",
    "worker": "媒体 Worker",
}

RedisChecker = Callable[[], Any]


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.replace(tzinfo=None)


async def _maybe_call_checker(checker: RedisChecker) -> tuple[bool, str]:
    result = checker()
    if inspect.isawaitable(result):
        result = await result
    ok, detail = result
    return bool(ok), str(detail or "")


async def _default_redis_checker() -> tuple[bool, str]:
    try:
        from app.core.rate_limiter import get_redis

        redis = await get_redis()
        await redis.ping()
        return True, "ok"
    except Exception as exc:
        return False, str(exc)[:500]


async def _event_needs_notification(db: AsyncSession, event_key: str) -> bool:
    status = await db.scalar(select(AlertEvent.status).where(AlertEvent.event_key == event_key))
    return status != "active"


async def _upsert_monitor_event(
    db: AsyncSession,
    *,
    event_key: str,
    category: str,
    event_type: str,
    level: str,
    title: str,
    detail: str,
    metric: str | None = None,
    metric_value: float | None = None,
    threshold: float | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    resource_name: str | None = None,
    payload: dict[str, Any] | None = None,
    send_notifications: bool = False,
) -> tuple[AlertEvent, bool]:
    should_notify = send_notifications and await _event_needs_notification(db, event_key)
    event = await upsert_alert_event(
        db,
        event_key=event_key,
        source_type="system",
        category=category,
        event_type=event_type,
        level=level,
        title=title,
        detail=detail,
        resource_type=resource_type,
        resource_id=resource_id,
        resource_name=resource_name,
        metric=metric,
        metric_value=metric_value,
        threshold=threshold,
        payload=payload,
        increment_trigger_count=should_notify,
    )
    await db.flush()

    if should_notify:
        await send_alert(
            title=title,
            content=f"{detail}\n\n告警类型: {category} / {event_type}",
            dedup_key=f"builtin_alert:{event_key}",
            alert_event_id=event.id,
        )
    return event, should_notify


def _task_snapshot(tasks: list[AsyncTask]) -> list[dict[str, Any]]:
    return [
        {
            "id": task.id,
            "task_type": task.task_type,
            "status": task.status,
            "model_name": task.model_name,
            "poll_failures": task.poll_failures,
            "created_at": task.created_at.isoformat() if task.created_at else None,
            "started_at": task.started_at.isoformat() if task.started_at else None,
            "last_polled_at": task.last_polled_at.isoformat() if task.last_polled_at else None,
            "error_message": (task.error_message or task.last_poll_error or "")[:200],
        }
        for task in tasks
    ]


async def evaluate_task_stability_alerts(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    send_notifications: bool = False,
) -> dict[str, int]:
    current_time = now or now_shanghai()
    active_event_keys: set[str] = set()
    notified = 0

    failed_window_start = current_time - timedelta(minutes=TASK_FAILURE_WINDOW_MINUTES)
    failed_filters = [
        AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
        AsyncTask.status == "failed",
        or_(
            AsyncTask.completed_at >= failed_window_start,
            and_(AsyncTask.completed_at.is_(None), AsyncTask.created_at >= failed_window_start),
        ),
    ]
    failed_count = int((await db.execute(select(func.count(AsyncTask.id)).where(*failed_filters))).scalar_one() or 0)
    if failed_count >= TASK_FAILURE_THRESHOLD:
        sample = (
            await db.execute(
                select(AsyncTask)
                .where(*failed_filters)
                .order_by(AsyncTask.created_at.desc())
                .limit(5)
            )
        ).scalars().all()
        event_key = "task_stability:failed_media_tasks"
        active_event_keys.add(event_key)
        _, did_notify = await _upsert_monitor_event(
            db,
            event_key=event_key,
            category="task",
            event_type="media_task_failures",
            level="warning",
            title=f"媒体任务失败偏多：{TASK_FAILURE_WINDOW_MINUTES} 分钟 {failed_count} 个",
            detail=f"最近 {TASK_FAILURE_WINDOW_MINUTES} 分钟媒体任务失败 {failed_count} 个，达到阈值 {TASK_FAILURE_THRESHOLD} 个。",
            resource_type="task",
            resource_name="媒体任务",
            metric="failed_task_count",
            metric_value=float(failed_count),
            threshold=float(TASK_FAILURE_THRESHOLD),
            payload={"window_minutes": TASK_FAILURE_WINDOW_MINUTES, "sample_tasks": _task_snapshot(sample)},
            send_notifications=send_notifications,
        )
        notified += int(did_notify)

    settings = get_settings()
    timeout_minutes = await get_runtime_int_config(
        "media_task_total_timeout_minutes",
        int(settings.MEDIA_TASK_TOTAL_TIMEOUT_MINUTES or 10),
        db=db,
        min_value=1,
    )
    stuck_cutoff = current_time - timedelta(minutes=timeout_minutes)
    stuck_filters = [
        AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
        AsyncTask.status.in_(ACTIVE_MEDIA_STATUSES),
        or_(
            and_(AsyncTask.started_at.is_not(None), AsyncTask.started_at <= stuck_cutoff),
            and_(AsyncTask.started_at.is_(None), AsyncTask.created_at <= stuck_cutoff),
        ),
    ]
    stuck_tasks = (
        await db.execute(
            select(AsyncTask)
            .where(*stuck_filters)
            .order_by(AsyncTask.created_at.asc())
            .limit(10)
        )
    ).scalars().all()
    if stuck_tasks:
        event_key = "task_stability:stuck_media_tasks"
        active_event_keys.add(event_key)
        _, did_notify = await _upsert_monitor_event(
            db,
            event_key=event_key,
            category="task",
            event_type="media_task_stuck",
            level="warning",
            title=f"媒体任务可能卡住：{len(stuck_tasks)} 个",
            detail=f"{len(stuck_tasks)} 个媒体任务运行或排队超过 {timeout_minutes} 分钟，请检查任务中心和 worker 状态。",
            resource_type="task",
            resource_name="媒体任务",
            metric="stuck_task_count",
            metric_value=float(len(stuck_tasks)),
            threshold=float(timeout_minutes),
            payload={"timeout_minutes": timeout_minutes, "sample_tasks": _task_snapshot(stuck_tasks)},
            send_notifications=send_notifications,
        )
        notified += int(did_notify)

    poll_failure_filters = [
        AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
        AsyncTask.status.in_(ACTIVE_MEDIA_STATUSES),
        AsyncTask.poll_failures >= TASK_POLL_FAILURE_THRESHOLD,
    ]
    poll_failure_tasks = (
        await db.execute(
            select(AsyncTask)
            .where(*poll_failure_filters)
            .order_by(AsyncTask.poll_failures.desc(), AsyncTask.created_at.asc())
            .limit(10)
        )
    ).scalars().all()
    if poll_failure_tasks:
        event_key = "task_stability:poll_failure_media_tasks"
        active_event_keys.add(event_key)
        _, did_notify = await _upsert_monitor_event(
            db,
            event_key=event_key,
            category="task",
            event_type="media_task_poll_failures",
            level="warning",
            title=f"媒体任务轮询异常：{len(poll_failure_tasks)} 个",
            detail=f"{len(poll_failure_tasks)} 个媒体任务连续轮询失败达到 {TASK_POLL_FAILURE_THRESHOLD} 次，请检查上游任务查询接口。",
            resource_type="task",
            resource_name="媒体任务",
            metric="poll_failure_task_count",
            metric_value=float(len(poll_failure_tasks)),
            threshold=float(TASK_POLL_FAILURE_THRESHOLD),
            payload={"sample_tasks": _task_snapshot(poll_failure_tasks)},
            send_notifications=send_notifications,
        )
        notified += int(did_notify)

    resolved = await resolve_missing_active_events(
        db,
        source_type="system",
        categories=["task"],
        active_event_keys=active_event_keys,
    )
    return {"active": len(active_event_keys), "resolved": resolved, "notified": notified}


async def record_component_heartbeat(
    db: AsyncSession,
    component: str,
    *,
    now: datetime | None = None,
) -> bool:
    key = HEARTBEAT_CONFIG_KEYS.get(component)
    if not key:
        return False
    current_time = now or now_shanghai()
    row = await db.get(SystemConfig, key)
    value = current_time.isoformat()
    description = f"{HEARTBEAT_LABELS.get(component, component)} 心跳时间"
    if row:
        row.value = value
        row.description = row.description or description
        row.updated_at = current_time
    else:
        db.add(SystemConfig(key=key, value=value, description=description, updated_at=current_time))
    return True


async def record_component_heartbeat_with_session(component: str) -> None:
    from app.database import async_session

    async with async_session() as db:
        await record_component_heartbeat(db, component)
        await db.commit()


async def evaluate_system_notification_alerts(
    db: AsyncSession,
    *,
    now: datetime | None = None,
    send_notifications: bool = False,
    redis_checker: RedisChecker | None = None,
) -> dict[str, int]:
    current_time = now or now_shanghai()
    active_event_keys: set[str] = set()
    notified = 0

    webhook_window_start = current_time - timedelta(minutes=WEBHOOK_FAILURE_WINDOW_MINUTES)
    webhook_failures = int(
        (
            await db.execute(
                select(func.count(AlertNotification.id)).where(
                    AlertNotification.status == "failed",
                    AlertNotification.created_at >= webhook_window_start,
                )
            )
        ).scalar_one()
        or 0
    )
    if webhook_failures >= WEBHOOK_FAILURE_THRESHOLD:
        event_key = "notification:webhook_failures"
        active_event_keys.add(event_key)
        recent_records = (
            await db.execute(
                select(AlertNotification)
                .where(
                    AlertNotification.status == "failed",
                    AlertNotification.created_at >= webhook_window_start,
                )
                .order_by(AlertNotification.created_at.desc())
                .limit(5)
            )
        ).scalars().all()
        _, did_notify = await _upsert_monitor_event(
            db,
            event_key=event_key,
            category="notification",
            event_type="webhook_failures",
            level="warning",
            title=f"Webhook 通知连续失败：{webhook_failures} 次",
            detail=f"最近 {WEBHOOK_FAILURE_WINDOW_MINUTES} 分钟 Webhook 通知失败 {webhook_failures} 次，请检查通知设置和机器人地址。",
            resource_type="webhook",
            resource_name="告警通知",
            metric="webhook_failure_count",
            metric_value=float(webhook_failures),
            threshold=float(WEBHOOK_FAILURE_THRESHOLD),
            payload={
                "window_minutes": WEBHOOK_FAILURE_WINDOW_MINUTES,
                "records": [
                    {
                        "id": item.id,
                        "title": item.title,
                        "channel_type": item.channel_type,
                        "error_message": item.error_message,
                        "response_status": item.response_status,
                        "created_at": item.created_at.isoformat() if item.created_at else None,
                    }
                    for item in recent_records
                ],
            },
            send_notifications=send_notifications,
        )
        notified += int(did_notify)

    for component, key in HEARTBEAT_CONFIG_KEYS.items():
        row = await db.get(SystemConfig, key)
        heartbeat_at = _parse_datetime(row.value if row else None)
        age_seconds = (
            (current_time - heartbeat_at).total_seconds()
            if heartbeat_at is not None
            else None
        )
        if heartbeat_at is None or age_seconds is None or age_seconds > HEARTBEAT_STALE_SECONDS:
            label = HEARTBEAT_LABELS.get(component, component)
            event_key = f"system_health:{component}_heartbeat_stale"
            active_event_keys.add(event_key)
            age_text = "从未上报心跳" if age_seconds is None else f"{int(age_seconds)} 秒未上报心跳"
            _, did_notify = await _upsert_monitor_event(
                db,
                event_key=event_key,
                category="system",
                event_type="heartbeat_stale",
                level="warning",
                title=f"{label} 心跳异常",
                detail=f"{label}{age_text}，请检查后台 worker 服务是否正常运行。",
                resource_type="runtime",
                resource_id=component,
                resource_name=label,
                metric=f"{component}_heartbeat_age_seconds",
                metric_value=float(age_seconds) if age_seconds is not None else None,
                threshold=float(HEARTBEAT_STALE_SECONDS),
                payload={
                    "component": component,
                    "heartbeat_at": heartbeat_at.isoformat() if heartbeat_at else None,
                    "age_seconds": age_seconds,
                },
                send_notifications=send_notifications,
            )
            notified += int(did_notify)

    checker = redis_checker or _default_redis_checker
    redis_ok, redis_detail = await _maybe_call_checker(checker)
    if not redis_ok:
        event_key = "system_health:redis_unavailable"
        active_event_keys.add(event_key)
        _, did_notify = await _upsert_monitor_event(
            db,
            event_key=event_key,
            category="system",
            event_type="redis_unavailable",
            level="warning",
            title="Redis 健康检查异常",
            detail=f"Redis ping 失败：{redis_detail}",
            resource_type="infrastructure",
            resource_id="redis",
            resource_name="Redis",
            metric="redis_health",
            metric_value=0.0,
            threshold=1.0,
            payload={"detail": redis_detail},
            send_notifications=send_notifications,
        )
        notified += int(did_notify)

    resolved = await resolve_missing_active_events(
        db,
        source_type="system",
        categories=["system", "notification"],
        active_event_keys=active_event_keys,
    )
    return {"active": len(active_event_keys), "resolved": resolved, "notified": notified}


async def evaluate_builtin_alerts(
    db: AsyncSession,
    *,
    send_notifications: bool = False,
    redis_checker: RedisChecker | None = None,
) -> dict[str, int]:
    task_result = await evaluate_task_stability_alerts(db, send_notifications=send_notifications)
    system_result = await evaluate_system_notification_alerts(
        db,
        send_notifications=send_notifications,
        redis_checker=redis_checker,
    )
    return {
        "active": task_result["active"] + system_result["active"],
        "resolved": task_result["resolved"] + system_result["resolved"],
        "notified": task_result["notified"] + system_result["notified"],
    }
