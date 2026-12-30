import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, func, exists, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import require_super_admin
from app.core.alert_events import resolve_missing_active_events, upsert_alert_event
from app.core.builtin_alert_monitor import evaluate_builtin_alerts
from app.core.channel_balance import refresh_channel_balance
from app.core.runtime_config import MEDIA_RUNTIME_CONFIG_DEFAULTS
from app.models.user import User
from app.models.api_key import ApiKey
from app.models.channel import Channel
from app.models.channel_cost import ChannelCostLog
from app.models.organization import Organization
from app.models.task import AsyncTask
from app.models.usage import UsageLog
from app.models.alerting import AlertEvent, AlertNotification
from app.models.config import SystemConfig, AuditLog
from app.config import now_shanghai, serialize_shanghai_datetime

router = APIRouter(tags=["系统管理"])

AUDIT_AUTH_ACTIONS = {
    "login",
    "change_password",
    "reset_password",
    "password_reset",
    "password_reset_send_code",
    "register_send_code",
    "self_register",
    "self_register_invite_code",
    "self_register_ref_code",
    "legal_consent",
}
AUDIT_CONFIG_ACTIONS = {"update_settings"}
AUDIT_BILLING_ACTIONS = {
    "recharge_org",
    "manual_balance_adjust",
    "refund_payment",
    "billing_terms_consent",
    "generate_distribution_settlement",
    "confirm_distribution_settlement",
    "mark_distribution_settlement_paid",
    "defer_distribution_settlement",
    "void_distribution_settlement",
    "delete_distribution_settlement",
    "upload_distribution_settlement_attachment",
    "delete_distribution_settlement_attachment",
}
AUDIT_NON_PLATFORM_ACTIONS = AUDIT_AUTH_ACTIONS | AUDIT_CONFIG_ACTIONS | AUDIT_BILLING_ACTIONS


def _parse_audit_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None

# ─── 默认配置 ────────────────────────────────────────────────────────────────
DEFAULT_SETTINGS = {
    "markup_rate":       {"value": "1.3",   "description": "全局计费倍率（用户实际收费 = 发布模型定价 × 倍率，1.0 表示按定价收费，1.3 表示加价 30%）"},
    "allow_register":    {"value": "false", "description": "是否开放自助注册（开启后仍需邮箱验证码）"},
    "default_rpm":       {"value": "20",    "description": "新用户默认 RPM 限制"},
    "default_quota":     {"value": "-1",    "description": "新用户默认额度（-1=无限）"},
    "media_generation_limit_per_minute": {"value": "3", "description": "单个用户图片/视频生成每分钟请求上限"},
    **MEDIA_RUNTIME_CONFIG_DEFAULTS,
    "experience_gift_amount": {"value": "5", "description": "新组织和新独立用户默认体验金（元）"},
    "user_invite_enabled": {"value": "true", "description": "是否开启普通用户邀请裂变"},
    "user_invite_reward_enabled": {"value": "true", "description": "是否开启普通用户邀请注册奖励"},
    "user_invite_reward_amount": {"value": "3", "description": "普通用户邀请注册奖励金额（元）"},
    "user_invite_reward_trigger": {"value": "register_success", "description": "普通用户邀请奖励触发点，第一版固定为注册成功"},
    "user_invite_daily_reward_limit": {"value": "5", "description": "单个邀请人每日自动入账次数上限"},
    "user_invite_risk_control_enabled": {"value": "true", "description": "是否开启用户邀请奖励风控"},
    "user_invite_pending_delay_hours": {"value": "24", "description": "可疑邀请奖励延迟发放小时数"},
    "user_invite_high_volume_threshold": {"value": "10", "description": "单个邀请人每日邀请达到该数量后要求真实行为验证"},
    "user_invite_high_volume_require_activity": {"value": "true", "description": "高频邀请奖励是否要求被邀请人成功调用或充值后发放"},
    "user_invite_medium_risk_score": {"value": "30", "description": "可疑邀请风险分阈值"},
    "user_invite_high_risk_score": {"value": "60", "description": "高危邀请风险分阈值"},
    "user_invite_ip_hour_limit": {"value": "3", "description": "同 IP 1 小时邀请注册阈值"},
    "user_invite_ip_day_limit": {"value": "5", "description": "同 IP 24 小时邀请注册阈值"},
    "user_invite_device_day_limit": {"value": "3", "description": "同设备 24 小时邀请注册阈值"},
    "user_invite_inviter_hour_limit": {"value": "5", "description": "同邀请人 1 小时邀请注册阈值"},
    "user_invite_inviter_day_limit": {"value": "20", "description": "同邀请人 24 小时邀请注册阈值"},
    "user_invite_domain_day_limit": {"value": "10", "description": "同邮箱域名 24 小时邀请注册阈值"},
    "user_invite_allow_org_users": {"value": "true", "description": "组织用户是否可以邀请并获得个人奖励"},
    "alert_webhook":     {"value": "",      "description": "告警 Webhook URL（钉钉/飞书/企业微信）"},
    "alert_webhook_type":{"value": "dingtalk", "description": "Webhook 类型：dingtalk/feishu/wecom"},
    "alert_low_balance_enabled": {"value": "true", "description": "是否启用组织低余额告警"},
    "alert_low_balance": {"value": "10",    "description": "组织余额低于此值时触发告警"},
    "alert_user_low_balance_enabled": {"value": "true", "description": "是否启用独立普通用户低余额告警"},
    "alert_user_low_balance": {"value": "10", "description": "独立普通用户余额低于此值时触发告警"},
    "maintenance_mode":  {"value": "false", "description": "维护模式（开启后拒绝所有 /v1/* API 请求，返回 503）"},
    "site_name":         {"value": "OG 大模型集市", "description": "站点名称"},
    "log_request_body":  {"value": "false", "description": "是否记录请求/响应体（启用会增加存储消耗）"},
}


async def _ensure_defaults(db: AsyncSession):
    """首次启动时插入默认配置"""
    for key, meta in DEFAULT_SETTINGS.items():
        existing = await db.execute(select(SystemConfig).where(SystemConfig.key == key))
        if not existing.scalar_one_or_none():
            db.add(SystemConfig(key=key, value=meta["value"], description=meta["description"]))


# ─── 系统设置 CRUD ────────────────────────────────────────────────────────────

@router.get("/settings")
async def get_settings_api(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    await _ensure_defaults(db)
    result = await db.execute(select(SystemConfig))
    rows = result.scalars().all()
    return {r.key: {"value": r.value, "description": r.description, "updated_at": r.updated_at} for r in rows}


def _serialize_value(value) -> str:
    """统一序列化配置值，确保布尔型保存为小写字符串"""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _config_bool(row: SystemConfig | None, default: bool = True) -> bool:
    if row is None or row.value is None:
        return default
    return str(row.value).strip().lower() in ("true", "1", "yes", "on")


@router.put("/settings")
async def update_settings(
    data: dict,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_super_admin),
):
    # 确保所有默认配置行存在，避免 PUT 找不到行而静默跳过
    await _ensure_defaults(db)
    await db.flush()

    changed = {}
    for key, value in data.items():
        if key not in DEFAULT_SETTINGS:
            continue
        result = await db.execute(select(SystemConfig).where(SystemConfig.key == key))
        row = result.scalar_one_or_none()
        new_val = _serialize_value(value)
        if row:
            old = row.value
            if old != new_val:
                row.value = new_val
                row.updated_at = now_shanghai()
                changed[key] = {"old": old, "new": new_val}
        else:
            db.add(SystemConfig(key=key, value=new_val,
                                description=DEFAULT_SETTINGS[key]["description"]))
            changed[key] = {"new": new_val}

    # 显式提交配置变更，确保持久化（不依赖 get_db 的 post-yield commit）
    await db.commit()

    if changed:
        try:
            db.add(AuditLog(
                user_id=user.id, username=user.username,
                action="update_settings", target_type="settings",
                detail=json.dumps(changed, ensure_ascii=False),
                ip=request.client.host if request.client else None,
            ))
            await db.commit()
        except Exception:
            pass  # 审计日志写失败不影响配置保存
        # 清除配置缓存，使新值立即生效
        from app.core.cache import invalidate_config_cache
        invalidate_config_cache()
    return {"message": "保存成功", "changed": list(changed.keys())}


# ─── 告警中心 ──────────────────────────────────────────────────────────────────

@router.get("/alerts/status")
async def get_alerts_status(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取当前告警状态：离线渠道、低余额组织、渠道余额风险"""
    await _ensure_defaults(db)

    # 读取告警阈值
    threshold_row = await db.execute(
        select(SystemConfig).where(SystemConfig.key == "alert_low_balance")
    )
    threshold = float((threshold_row.scalar_one_or_none() or SystemConfig(value="10")).value)
    org_balance_enabled_row = await db.execute(
        select(SystemConfig).where(SystemConfig.key == "alert_low_balance_enabled")
    )
    org_balance_enabled = _config_bool(org_balance_enabled_row.scalar_one_or_none(), True)
    user_threshold_row = await db.execute(
        select(SystemConfig).where(SystemConfig.key == "alert_user_low_balance")
    )
    user_threshold = float((user_threshold_row.scalar_one_or_none() or SystemConfig(value="10")).value)
    user_balance_enabled_row = await db.execute(
        select(SystemConfig).where(SystemConfig.key == "alert_user_low_balance_enabled")
    )
    user_balance_enabled = _config_bool(user_balance_enabled_row.scalar_one_or_none(), True)

    # 离线/降级渠道
    channels_result = await db.execute(
        select(Channel).where(Channel.is_active == True, Channel.status.in_(["down", "degraded"]))
    )
    down_channels = [
        {
            "id": c.id, "name": c.name, "status": c.status,
            "consecutive_failures": c.consecutive_failures,
            "last_check": c.last_health_check.isoformat() if c.last_health_check else None,
        }
        for c in channels_result.scalars().all()
    ]

    balance_channels_result = await db.execute(
        select(Channel).where(Channel.is_active == True)
    )
    balance_alert_channels = []
    for channel in balance_channels_result.scalars().all():
        refresh_channel_balance(channel)
        if channel.balance_monitoring_mode == "disabled" or channel.balance_account_type == "self_hosted":
            continue
        if channel.balance_status in {"low", "exhausted", "unknown"} or channel.balance_freshness_status in {"expired", "unknown"}:
            balance_alert_channels.append({
                "id": channel.id,
                "name": channel.name,
                "estimated_balance": channel.estimated_balance,
                "status": channel.balance_status,
                "freshness": channel.balance_freshness_status,
                "low_threshold": channel.low_balance_threshold,
                "updated_at": channel.reported_balance_updated_at.isoformat() if channel.reported_balance_updated_at else None,
            })

    # 低余额组织
    low_balance_orgs = []
    if org_balance_enabled:
        orgs_result = await db.execute(
            select(Organization).where(
                Organization.is_active == True,
                Organization.balance <= threshold,
            )
        )
        low_balance_orgs = [
            {"id": o.id, "name": o.name, "balance": o.balance, "threshold": threshold}
            for o in orgs_result.scalars().all()
        ]

    # 低余额独立普通用户。仅监控有启用 API Key 且仍有正余额的账号，避免未使用账号刷屏。
    low_balance_users = []
    if user_balance_enabled and user_threshold > 0:
        active_api_key_exists = exists().where(
            ApiKey.user_id == User.id,
            ApiKey.is_active == True,
        )
        users_result = await db.execute(
            select(User).where(
                User.is_active == True,
                User.role == "user",
                User.org_id == None,
                User.balance > 0,
                User.balance <= user_threshold,
                active_api_key_exists,
            )
            .order_by(User.balance.asc(), User.username.asc())
        )
        low_balance_users = [
            {"id": u.id, "username": u.username, "balance": u.balance, "threshold": user_threshold}
            for u in users_result.scalars().all()
        ]

    # 汇总告警数
    active_event_keys: set[str] = set()
    for c in down_channels:
        event_key = f"channel_status:{c['id']}"
        active_event_keys.add(event_key)
        await upsert_alert_event(
            db,
            event_key=event_key,
            source_type="system",
            category="channel",
            event_type="channel_down" if c["status"] == "down" else "channel_degraded",
            level="error" if c["status"] == "down" else "warning",
            title=f"渠道{'离线' if c['status'] == 'down' else '降级'}：{c['name']}",
            detail=f"连续失败 {c['consecutive_failures']} 次",
            resource_type="channel",
            resource_id=c["id"],
            resource_name=c["name"],
            payload=c,
            increment_trigger_count=False,
        )
    for o in low_balance_orgs:
        event_key = f"org_balance:{o['id']}"
        active_event_keys.add(event_key)
        await upsert_alert_event(
            db,
            event_key=event_key,
            source_type="system",
            category="balance",
            event_type="low_balance",
            level="warning",
            title=f"组织余额不足：{o['name']}",
            detail=f"余额 ¥{o['balance']:.2f}，低于阈值 ¥{o['threshold']:.2f}",
            resource_type="organization",
            resource_id=o["id"],
            resource_name=o["name"],
            threshold=o["threshold"],
            metric="balance",
            metric_value=o["balance"],
            payload=o,
            increment_trigger_count=False,
        )
    if low_balance_users:
        min_user_balance = min(u["balance"] for u in low_balance_users)
        event_key = "user_balance:summary"
        active_event_keys.add(event_key)
        await upsert_alert_event(
            db,
            event_key=event_key,
            source_type="system",
            category="balance",
            event_type="user_low_balance",
            level="warning",
            title=f"普通用户余额不足：{len(low_balance_users)} 个用户",
            detail=f"{len(low_balance_users)} 个普通用户余额低于阈值 ¥{user_threshold:.2f}，最低余额 ¥{min_user_balance:.2f}",
            resource_type="user",
            resource_id=None,
            resource_name="普通用户余额",
            threshold=user_threshold,
            metric="user_balance",
            metric_value=min_user_balance,
            payload={
                "count": len(low_balance_users),
                "threshold": user_threshold,
                "users": low_balance_users[:20],
            },
            increment_trigger_count=False,
        )
    for c in balance_alert_channels:
        event_key = f"channel_balance:{c['id']}"
        active_event_keys.add(event_key)
        await upsert_alert_event(
            db,
            event_key=event_key,
            source_type="system",
            category="balance",
            event_type=f"channel_balance_{c['status'] or 'unknown'}",
            level="error" if c["status"] in {"critical", "exhausted"} else "warning",
            title=f"渠道余额告警：{c['name']}",
            detail=(
                f"估算余额 {('¥' + format(c['estimated_balance'], '.2f')) if c['estimated_balance'] is not None else '未知'}，"
                f"状态 {c['status'] or 'unknown'}，时效 {c['freshness'] or 'unknown'}"
            ),
            resource_type="channel",
            resource_id=c["id"],
            resource_name=c["name"],
            threshold=c["low_threshold"],
            metric="channel_balance",
            metric_value=c["estimated_balance"],
            payload=c,
            increment_trigger_count=False,
        )

    await resolve_missing_active_events(
        db,
        source_type="system",
        categories=["channel", "balance"],
        active_event_keys=active_event_keys,
    )
    builtin_alert_result = await evaluate_builtin_alerts(db, send_notifications=False)
    await db.flush()

    event_result = await db.execute(
        select(AlertEvent)
        .where(AlertEvent.status == "active")
        .order_by(AlertEvent.last_triggered_at.desc())
    )
    active_events = event_result.scalars().all()
    alerts = [
        {
            "id": event.id,
            "type": event.event_type,
            "category": event.category,
            "level": event.level,
            "title": event.title,
            "detail": event.detail or "",
            "time": serialize_shanghai_datetime(event.last_triggered_at),
            "resource_type": event.resource_type,
            "resource_id": event.resource_id,
            "resource_name": event.resource_name,
            "status": event.status,
            "source_type": event.source_type,
            "metric": event.metric,
            "metric_value": event.metric_value,
            "threshold": event.threshold,
            "trigger_count": event.trigger_count,
        }
        for event in active_events
    ]
    notification_result = await db.execute(
        select(AlertNotification)
        .order_by(AlertNotification.created_at.desc())
        .limit(20)
    )
    notification_records = [
        {
            "id": item.id,
            "alert_event_id": item.alert_event_id,
            "dedup_key": item.dedup_key,
            "title": item.title,
            "channel_type": item.channel_type,
            "status": item.status,
            "error_message": item.error_message,
            "response_status": item.response_status,
            "created_at": serialize_shanghai_datetime(item.created_at),
        }
        for item in notification_result.scalars().all()
    ]
    return {
        "alerts": alerts,
        "summary": {
            "total": len(alerts),
            "error": sum(1 for a in alerts if a["level"] == "error"),
            "warning": sum(1 for a in alerts if a["level"] == "warning"),
        },
        "down_channels": down_channels,
        "channel_balance_alerts": balance_alert_channels,
        "reconciliation_alerts": {
            "failed_task_charge_pending_refund": 0,
            "failed_task_cost_not_reversed": 0,
            "unprofitable_requests": 0,
        },
        "low_balance_orgs": low_balance_orgs,
        "low_balance_users": low_balance_users,
        "notification_records": notification_records,
        "builtin_alerts": builtin_alert_result,
        "threshold": threshold,
        "user_threshold": user_threshold,
        "low_balance_enabled": org_balance_enabled,
        "user_low_balance_enabled": user_balance_enabled,
    }


@router.post("/alerts/test-webhook")
async def test_webhook(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """发送测试告警到已配置的 Webhook"""
    from app.core.alerts import send_alert
    # 清空 dedup 缓存，强制发送
    from app.core.alerts import _alert_sent
    _alert_sent.pop("test_webhook", None)

    await send_alert(
        title="Webhook 连通测试",
        content="这是一条来自 OG 大模型集市 的测试告警消息，说明您的 Webhook 配置正确。",
        dedup_key="test_webhook",
    )

    # 检查是否配置了 webhook
    result = await db.execute(
        select(SystemConfig).where(SystemConfig.key == "alert_webhook")
    )
    row = result.scalar_one_or_none()
    if not row or not row.value:
        raise HTTPException(status_code=400, detail="未配置 Webhook URL，请先在系统设置中填写")

    return {"message": "测试消息已发送，请检查您的通知渠道"}


# ─── 审计日志 ──────────────────────────────────────────────────────────────────

@router.get("/audit-logs")
async def list_audit_logs(
    page: int = 1,
    page_size: int = 50,
    action: str | None = None,
    category: str | None = None,
    keyword: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    user_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    base = select(AuditLog)
    if action:
        base = base.where(AuditLog.action == action)
    elif category == "auth":
        base = base.where(AuditLog.action.in_(AUDIT_AUTH_ACTIONS))
    elif category == "config":
        base = base.where(AuditLog.action.in_(AUDIT_CONFIG_ACTIONS))
    elif category == "billing":
        base = base.where(AuditLog.action.in_(AUDIT_BILLING_ACTIONS))
    elif category == "platform":
        base = base.where(AuditLog.action.notin_(AUDIT_NON_PLATFORM_ACTIONS))
    if user_id:
        base = base.where(AuditLog.user_id == user_id)
    if keyword and keyword.strip():
        pattern = f"%{keyword.strip()}%"
        base = base.where(or_(
            AuditLog.username.ilike(pattern),
            AuditLog.target_name.ilike(pattern),
            AuditLog.target_type.ilike(pattern),
            AuditLog.action.ilike(pattern),
            AuditLog.detail.ilike(pattern),
            AuditLog.ip.ilike(pattern),
        ))
    parsed_start = _parse_audit_datetime(start_date)
    if parsed_start:
        base = base.where(AuditLog.created_at >= parsed_start)
    parsed_end = _parse_audit_datetime(end_date)
    if parsed_end:
        base = base.where(AuditLog.created_at <= parsed_end)

    count_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = count_result.scalar() or 0

    query = base.order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()
    return {
        "total": total,
        "items": [
            {
                "id": l.id, "username": l.username, "action": l.action,
                "target_type": l.target_type, "target_name": l.target_name,
                "detail": l.detail, "ip": l.ip,
                "created_at": serialize_shanghai_datetime(l.created_at),
            }
            for l in logs
        ],
    }


# ─── 任务管理 ──────────────────────────────────────────────────────────────────

@router.get("/settings/tasks-legacy")
async def list_admin_tasks(
    task_type: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """管理员查看所有异步任务"""
    from app.models.task import AsyncTask as AT
    from app.core.task_service import task_to_dict
    import logging

    logger = logging.getLogger(__name__)

    query = select(AT).order_by(AT.created_at.desc())
    if task_type:
        query = query.where(AT.task_type == task_type)
    if status:
        query = query.where(AT.status == status)
    query = query.offset(offset).limit(limit)
    result = await db.execute(query)
    tasks = result.scalars().all()

    # 调试日志：检查视频任务的 result_url
    for t in tasks:
        if t.task_type == "video" and t.status == "success":
            logger.info(f"Task {t.id}: result_url={t.result_url[:80] if t.result_url else 'None'}...")

    return {"tasks": [task_to_dict(t) for t in tasks]}


@router.post("/settings/tasks-legacy/{task_id}/cancel")
async def cancel_admin_task(
    task_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """管理员取消异步任务"""
    from app.models.task import AsyncTask as AT
    result = await db.execute(select(AT).where(AT.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(404, "任务不存在")

    if task.status not in ("pending", "running"):
        raise HTTPException(400, "任务无法取消(已完成或已取消)")

    task.status = "cancelled"
    task.completed_at = now_shanghai()
    await db.flush()
    return {"message": "已取消"}
