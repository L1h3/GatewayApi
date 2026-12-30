import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.config import AlertRule


RECOMMENDED_ALERT_RULES: list[dict[str, Any]] = [
    {
        "name": "推荐：平台错误率过高",
        "metric": "error_rate",
        "operator": "gte",
        "threshold": 0.5,
        "window_minutes": 15,
        "is_active": True,
    },
    {
        "name": "推荐：平均延迟严重偏高",
        "metric": "latency_avg",
        "operator": "gte",
        "threshold": 30000,
        "window_minutes": 15,
        "is_active": True,
    },
    {
        "name": "推荐：首 Token 延迟严重偏高",
        "metric": "ttft_avg",
        "operator": "gte",
        "threshold": 15000,
        "window_minutes": 15,
        "is_active": True,
    },
    {
        "name": "推荐：请求量突增观察",
        "metric": "request_count",
        "operator": "gte",
        "threshold": 300,
        "window_minutes": 5,
        "is_active": False,
    },
]


def _serialize_rule(rule: AlertRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": rule.name,
        "is_active": rule.is_active,
        "metric": rule.metric,
        "operator": rule.operator,
        "threshold": rule.threshold,
        "window_minutes": rule.window_minutes,
        "channel_id": rule.channel_id,
        "model_name": rule.model_name,
        "webhook_url": rule.webhook_url,
        "last_triggered_at": rule.last_triggered_at.isoformat() if rule.last_triggered_at else None,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
    }


async def create_recommended_alert_rules(db: AsyncSession) -> dict[str, Any]:
    names = [item["name"] for item in RECOMMENDED_ALERT_RULES]
    existing_result = await db.execute(select(AlertRule).where(AlertRule.name.in_(names)))
    existing_by_name = {rule.name: rule for rule in existing_result.scalars().all()}

    created: list[AlertRule] = []
    skipped: list[AlertRule] = []
    for item in RECOMMENDED_ALERT_RULES:
        existing = existing_by_name.get(item["name"])
        if existing:
            skipped.append(existing)
            continue
        rule = AlertRule(
            id=str(uuid.uuid4()),
            name=item["name"],
            metric=item["metric"],
            operator=item["operator"],
            threshold=item["threshold"],
            window_minutes=item["window_minutes"],
            is_active=item["is_active"],
            channel_id=None,
            model_name=None,
            webhook_url=None,
        )
        db.add(rule)
        created.append(rule)

    await db.flush()
    return {
        "created_count": len(created),
        "skipped_count": len(skipped),
        "created": [_serialize_rule(rule) for rule in created],
        "skipped": [_serialize_rule(rule) for rule in skipped],
    }
