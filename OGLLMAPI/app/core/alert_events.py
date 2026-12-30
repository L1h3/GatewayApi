import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.models.alerting import AlertEvent, AlertNotification


async def upsert_alert_event(
    db: AsyncSession,
    *,
    event_key: str,
    category: str,
    event_type: str,
    level: str,
    title: str,
    detail: str | None = None,
    source_type: str = "system",
    resource_type: str | None = None,
    resource_id: str | None = None,
    resource_name: str | None = None,
    rule_id: str | None = None,
    metric: str | None = None,
    metric_value: float | None = None,
    threshold: float | None = None,
    payload: dict[str, Any] | None = None,
    increment_trigger_count: bool = True,
) -> AlertEvent:
    """Create or update an active alert event by stable business key."""
    now = now_shanghai()
    result = await db.execute(select(AlertEvent).where(AlertEvent.event_key == event_key))
    event = result.scalar_one_or_none()
    payload_json = json.dumps(payload, ensure_ascii=False) if payload is not None else None

    if event:
        event.source_type = source_type
        event.category = category
        event.event_type = event_type
        event.level = level
        event.status = "active"
        event.title = title
        event.detail = detail
        event.resource_type = resource_type
        event.resource_id = resource_id
        event.resource_name = resource_name
        event.rule_id = rule_id
        event.metric = metric
        event.metric_value = metric_value
        event.threshold = threshold
        event.payload_json = payload_json
        if increment_trigger_count:
            event.trigger_count = (event.trigger_count or 0) + 1
        event.last_triggered_at = now
        event.resolved_at = None
        return event

    event = AlertEvent(
        id=str(uuid.uuid4()),
        event_key=event_key,
        source_type=source_type,
        category=category,
        event_type=event_type,
        level=level,
        status="active",
        title=title,
        detail=detail,
        resource_type=resource_type,
        resource_id=resource_id,
        resource_name=resource_name,
        rule_id=rule_id,
        metric=metric,
        metric_value=metric_value,
        threshold=threshold,
        payload_json=payload_json,
        first_triggered_at=now,
        last_triggered_at=now,
    )
    db.add(event)
    return event


async def record_notification_result(
    db: AsyncSession,
    *,
    title: str,
    channel_type: str,
    status: str,
    alert_event_id: str | None = None,
    dedup_key: str | None = None,
    error_message: str | None = None,
    response_status: int | None = None,
) -> AlertNotification:
    record = AlertNotification(
        alert_event_id=alert_event_id,
        dedup_key=dedup_key,
        title=title,
        channel_type=channel_type,
        status=status,
        error_message=error_message,
        response_status=response_status,
    )
    db.add(record)
    return record


async def resolve_alert_event(db: AsyncSession, *, event_key: str) -> bool:
    result = await db.execute(
        select(AlertEvent).where(
            AlertEvent.event_key == event_key,
            AlertEvent.status == "active",
        )
    )
    event = result.scalar_one_or_none()
    if not event:
        return False

    now = now_shanghai()
    event.status = "resolved"
    event.resolved_at = now
    event.updated_at = now
    return True


async def resolve_missing_active_events(
    db: AsyncSession,
    *,
    source_type: str,
    categories: list[str],
    active_event_keys: set[str],
) -> int:
    """Resolve active system events that disappeared from the latest snapshot."""
    result = await db.execute(
        select(AlertEvent).where(
            AlertEvent.source_type == source_type,
            AlertEvent.status == "active",
            AlertEvent.category.in_(categories),
        )
    )
    now = now_shanghai()
    resolved = 0
    for event in result.scalars().all():
        if event.event_key in active_event_keys:
            continue
        event.status = "resolved"
        event.resolved_at = now
        event.updated_at = now
        resolved += 1
    return resolved
