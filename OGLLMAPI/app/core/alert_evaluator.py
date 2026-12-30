"""告警规则评估引擎"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func, and_

from app.database import async_session
from app.core.usage_status import FAILURE_STATUSES
from app.models.config import AlertRule
from app.models.usage import UsageLog
from app.core.alerts import send_alert
from app.core.alert_events import resolve_alert_event, upsert_alert_event
from app.core import builtin_alert_monitor
from app.config import now_shanghai

logger = logging.getLogger(__name__)

# 运算符映射
_OPERATORS = {
    "gt": lambda v, t: v > t,
    "lt": lambda v, t: v < t,
    "gte": lambda v, t: v >= t,
    "lte": lambda v, t: v <= t,
    "eq": lambda v, t: v == t,
}

# 告警冷却: 同一规则触发后 5 分钟内不重复触发
_RULE_COOLDOWN_SECONDS = 300


def _metric_category(metric: str) -> str:
    if metric in {"error_rate", "latency_avg", "ttft_avg"}:
        return "quality"
    if metric == "request_count":
        return "traffic"
    if metric == "balance":
        return "balance"
    return "other"


async def evaluate_all_rules() -> int:
    """评估所有活跃的告警规则，返回触发的规则数"""
    triggered_count = 0

    try:
        async with async_session() as db:
            result = await db.execute(
                select(AlertRule).where(AlertRule.is_active == True)
            )
            rules = result.scalars().all()

            for rule in rules:
                try:
                    triggered = await _evaluate_rule(db, rule)
                    if triggered:
                        triggered_count += 1
                except Exception as e:
                    logger.error(f"Error evaluating rule '{rule.name}': {e}")

            builtin_result = await builtin_alert_monitor.evaluate_builtin_alerts(
                db,
                send_notifications=True,
            )
            triggered_count += int(builtin_result.get("notified", 0))

            await db.commit()
    except Exception as e:
        logger.error(f"Error in evaluate_all_rules: {e}")

    return triggered_count


async def _evaluate_rule(db, rule: AlertRule) -> bool:
    """评估单条规则，返回是否触发"""
    if rule.metric == "balance":
        # 余额风险已归入内置余额规则，历史自定义余额规则不再参与触发。
        await resolve_alert_event(db, event_key=f"rule:{rule.id}")
        return False

    now = now_shanghai()

    # 冷却检查
    if rule.last_triggered_at:
        elapsed = (now - rule.last_triggered_at).total_seconds()
        if elapsed < _RULE_COOLDOWN_SECONDS:
            return False

    window_start = now - timedelta(minutes=rule.window_minutes)
    op_func = _OPERATORS.get(rule.operator)
    if not op_func:
        return False

    value = await _compute_metric(db, rule, window_start, now)
    if value is None:
        return False

    event_key = f"rule:{rule.id}"
    if op_func(value, rule.threshold):
        # 触发告警
        rule.last_triggered_at = now

        # 发送告警
        op_labels = {"gt": ">", "lt": "<", "gte": ">=", "lte": "<=", "eq": "="}
        scope = ""
        if rule.model_name:
            scope += f"，模型: {rule.model_name}"
        if rule.channel_id:
            scope += f"，渠道: {rule.channel_id}"

        detail = (
            f"指标 {rule.metric} 当前值 {value:.4f}，"
            f"触发条件 {op_labels.get(rule.operator, rule.operator)} {rule.threshold}，"
            f"时间窗口 {rule.window_minutes} 分钟{scope}"
        )
        event = await upsert_alert_event(
            db,
            event_key=event_key,
            source_type="rule",
            category=_metric_category(rule.metric),
            event_type="rule_triggered",
            level="warning",
            title=f"告警触发：{rule.name}",
            detail=detail,
            resource_type="channel" if rule.channel_id else ("model" if rule.model_name else None),
            resource_id=rule.channel_id or rule.model_name,
            resource_name=rule.model_name or rule.channel_id,
            rule_id=rule.id,
            metric=rule.metric,
            metric_value=value,
            threshold=rule.threshold,
            payload={
                "operator": rule.operator,
                "window_minutes": rule.window_minutes,
                "model_name": rule.model_name,
                "channel_id": rule.channel_id,
            },
        )
        await db.flush()

        await send_alert(
            title=f"告警触发：{rule.name}",
            content=(
                f"规则 **{rule.name}** 已触发\n\n"
                f"- 指标: {rule.metric}\n"
                f"- 条件: {op_labels.get(rule.operator, rule.operator)} {rule.threshold}\n"
                f"- 当前值: {value:.4f}\n"
                f"- 时间窗口: {rule.window_minutes} 分钟{scope}"
            ),
            dedup_key=f"alert_rule:{rule.id}",
            alert_event_id=event.id,
        )

        logger.info(f"Alert rule triggered: {rule.name} (value={value}, threshold={rule.threshold})")
        return True

    await resolve_alert_event(db, event_key=event_key)
    return False


async def _compute_metric(db, rule: AlertRule, window_start: datetime, window_end: datetime) -> float | None:
    """计算指定时间窗口内的指标值"""
    metric = rule.metric

    # 构建基础过滤条件
    base_filters = [
        UsageLog.created_at >= window_start,
        UsageLog.created_at <= window_end,
    ]
    if rule.channel_id:
        base_filters.append(UsageLog.channel_id == rule.channel_id)
    if rule.model_name:
        base_filters.append(UsageLog.model == rule.model_name)

    if metric == "error_rate":
        total_q = select(func.count(UsageLog.id)).where(*base_filters)
        total = (await db.execute(total_q)).scalar() or 0
        if total == 0:
            return None
        error_q = select(func.count(UsageLog.id)).where(
            *base_filters, UsageLog.status.in_(FAILURE_STATUSES)
        )
        errors = (await db.execute(error_q)).scalar() or 0
        return errors / total

    elif metric == "latency_avg":
        q = select(func.avg(UsageLog.latency_ms)).where(*base_filters)
        result = (await db.execute(q)).scalar()
        return float(result) if result is not None else None

    elif metric == "ttft_avg":
        q = select(func.avg(UsageLog.ttft_ms)).where(
            *base_filters, UsageLog.ttft_ms != None
        )
        result = (await db.execute(q)).scalar()
        return float(result) if result is not None else None

    elif metric == "request_count":
        q = select(func.count(UsageLog.id)).where(*base_filters)
        return float((await db.execute(q)).scalar() or 0)

    elif metric == "balance":
        # 特殊: 检查组织最低余额，不基于 UsageLog。
        # 供应商余额由渠道余额风控处理，独立普通用户余额由告警状态快照处理。
        from app.models.organization import Organization
        q = select(func.min(Organization.balance)).where(Organization.is_active == True)
        result = (await db.execute(q)).scalar()
        return float(result) if result is not None else None

    return None
