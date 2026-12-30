import ast
import csv
import io
import json
import uuid
from datetime import datetime, timedelta, date, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func, cast, case, Date, Integer, or_, and_, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import get_current_user, is_super_admin, is_org_admin, require_super_admin
from app.models.user import User
from app.models.api_key import ApiKey
from app.models.usage import UsageLog
from app.models.channel import Channel, ChannelModel
from app.models.channel_cost import ChannelCostLog
from app.models.balance_adjustment import BalanceAdjustment
from app.models.reconciliation_issue import ReconciliationIssue
from app.models.organization import Organization
from app.models.task import AsyncTask
from app.models.task_error_log import TaskErrorLog
from app.models.config import AlertRule, SystemConfig
from app.models.published_model import PublishedModel
from app.schemas.schemas import UsageResponse, UsageSummary
from app.config import now_shanghai
from app.core.media_task_limits import ACTIVE_MEDIA_STATUSES, MEDIA_TASK_TYPES
from app.core.usage_status import FAILURE_STATUSES


def _strip_tz(dt: datetime | None) -> datetime | None:
    """Normalize datetimes to Shanghai local naive timestamps used by the DB."""
    if dt is None:
        return None
    if dt.tzinfo:
        return dt.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
    return dt


def _system_config_bool(row: SystemConfig | None, default: bool = True) -> bool:
    if row is None:
        return default
    return str(row.value).strip().lower() not in {"false", "0", "no", "off", ""}


def _system_config_float(row: SystemConfig | None, default: float) -> float:
    if row is None:
        return default
    try:
        return float(row.value)
    except (TypeError, ValueError):
        return default


def _dashboard_days_window(
    days: int | str | None,
    *,
    default_days: int = 7,
    max_days: int = 365,
) -> tuple[datetime | None, str, int | None]:
    raw_value = default_days if days in (None, "") else days
    if isinstance(raw_value, str):
        normalized = raw_value.strip().lower()
        if normalized in {"all", "全部", "全部时间", "所有时间"}:
            return None, "所有时间", None
        try:
            day_count = int(normalized)
        except ValueError:
            raise HTTPException(status_code=422, detail="days must be an integer or all")
    else:
        day_count = int(raw_value)

    if day_count < 1 or day_count > max_days:
        raise HTTPException(status_code=422, detail=f"days must be between 1 and {max_days}, or all")
    return now_shanghai() - timedelta(days=day_count), f"最近{day_count}天", day_count


def _dashboard_range_window(
    days: int | str | None,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    default_days: int = 7,
    max_days: int = 365,
) -> tuple[datetime | None, datetime | None, str, int | None]:
    range_start = _strip_tz(start_date)
    range_end = _strip_tz(end_date)
    if range_start or range_end:
        if range_start and range_end and range_end <= range_start:
            raise HTTPException(status_code=422, detail="end_date must be after start_date")
        day_count = None
        if range_start and range_end:
            day_count = max((range_end.date() - range_start.date()).days, 1)
        return range_start, range_end, "自定义范围", day_count

    since, period, day_count = _dashboard_days_window(
        days,
        default_days=default_days,
        max_days=max_days,
    )
    return since, None, period, day_count


def _range_dates(
    rows,
    *,
    range_start: datetime | None,
    range_end: datetime | None,
    day_count: int | None,
) -> list[date]:
    today = now_shanghai().date()
    if range_start and range_end:
        start_day = range_start.date()
        last_day = (range_end - timedelta(microseconds=1)).date()
        total_days = max((last_day - start_day).days + 1, 1)
        if total_days > 365:
            start_day = last_day - timedelta(days=364)
        return [start_day + timedelta(days=i) for i in range((last_day - start_day).days + 1)]

    if day_count is None:
        if rows:
            first_day = min(r[0] for r in rows)
            if isinstance(first_day, datetime):
                first_day = first_day.date()
            start_day = max(first_day, today - timedelta(days=365))
        else:
            start_day = today
        return [start_day + timedelta(days=i) for i in range((today - start_day).days + 1)]

    return [(now_shanghai() - timedelta(days=day_count - 1 - i)).date() for i in range(day_count)]


TREND_GRANULARITIES = ("day", "week", "month")


def _trend_bucket_expr(granularity: str, dialect_name: str):
    """时间桶 SQL 表达式；PostgreSQL 用 date_trunc/cast，SQLite（测试）用 strftime
    （SQLite 的 CAST(datetime AS DATE) 走 NUMERIC 亲和性会截成整数，不可用）"""
    col = UsageLog.created_at
    if granularity == "day":
        if dialect_name == "postgresql":
            return cast(col, Date)
        return func.strftime("%Y-%m-%d", col)
    if dialect_name == "postgresql":
        return func.date_trunc(granularity, col)
    if granularity == "month":
        return func.strftime("%Y-%m", col)
    # SQLite 周桶：回退到本周周一（weekday 1 为周一）
    return func.date(func.strftime("%Y-%m-%d", col), "-6 days", "weekday 1")


def _bucket_to_date(value, granularity: str) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        if granularity == "month":
            year, month = text.split("-")[:2]
            return date(int(year), int(month), 1)
        return date.fromisoformat(text[:10])
    except (ValueError, TypeError):
        return None


def _generate_trend_buckets(
    granularity: str,
    bucket_dates: list[date],
    range_start: datetime | None,
    range_end: datetime | None,
) -> list[date]:
    """生成周/月粒度的连续桶起点，用于缺失时段补 0。"""
    today = now_shanghai().date()
    if range_start:
        anchor = range_start.date()
    elif bucket_dates:
        anchor = min(bucket_dates)
    else:
        return [today]
    last = (range_end - timedelta(microseconds=1)).date() if range_end else today
    if granularity == "week":
        anchor = anchor - timedelta(days=anchor.weekday())
    elif granularity == "month":
        anchor = anchor.replace(day=1)

    buckets: list[date] = []
    cursor = anchor
    while cursor <= last and len(buckets) < 600:
        buckets.append(cursor)
        if granularity == "week":
            cursor = cursor + timedelta(days=7)
        elif cursor.month == 12:
            cursor = cursor.replace(year=cursor.year + 1, month=1)
        else:
            cursor = cursor.replace(month=cursor.month + 1)
    return buckets


router = APIRouter(prefix="/billing", tags=["计费统计"])

RECONCILIATION_LIMIT = 100
RECONCILIATION_STATUSES = {"open", "processing", "resolved", "ignored"}


def _apply_usage_status_filter(query, status_filter: str | None):
    if not status_filter:
        return query
    if status_filter == "failed":
        return query.where(UsageLog.status.in_(FAILURE_STATUSES))
    if status_filter == "non_success":
        return query.where(UsageLog.status != "success")
    return query.where(UsageLog.status == status_filter)


def _apply_permission_filter(query, user: User):
    """按权限过滤数据"""
    if is_super_admin(user):
        return query
    elif is_org_admin(user) and user.org_id:
        return query.where(UsageLog.org_id == user.org_id)
    else:
        return query.where(UsageLog.user_id == user.id)


def _token_sum_expr():
    """Token 汇总口径：排除按次/按秒计费的记录（其 token 数无意义）"""
    return func.coalesce(func.sum(
        case((UsageLog.billing_unit.notin_(["request", "second"]), UsageLog.total_tokens), else_=0)
    ), 0)


def _apply_usage_scope_filters(query, user: User, user_id: str | None, org_id: str | None):
    """使用记录下钻过滤：org_admin 可按本组织成员过滤；super_admin 的 org_id=personal 表示无组织用户"""
    if user_id and (is_super_admin(user) or (is_org_admin(user) and user.org_id)):
        query = query.where(UsageLog.user_id == user_id)
    if org_id and is_super_admin(user):
        if org_id == "personal":
            query = query.where(UsageLog.org_id.is_(None))
        else:
            query = query.where(UsageLog.org_id == org_id)
    return query


BILLING_BREAKDOWN_UNITS = (
    ("token", "按 Token"),
    ("request", "按次"),
    ("second", "按秒"),
)


def _normalize_billing_unit(unit: str | None) -> str:
    return unit if unit in {"request", "second"} else "token"


def _format_billing_breakdown(rows, include_cost: bool = False) -> list[dict]:
    buckets = {
        unit: {
            "unit": unit,
            "label": label,
            "records": 0,
            "tokens": 0,
            "billed_requests": 0,
            "billed_seconds": 0,
            "charge": 0.0,
            "cost": 0.0,
            "share": 0.0,
        }
        for unit, label in BILLING_BREAKDOWN_UNITS
    }

    for row in rows:
        unit = _normalize_billing_unit(row[0])
        bucket = buckets[unit]
        bucket["records"] += int(row[1] or 0)
        bucket["tokens"] += int(row[2] or 0)
        bucket["billed_requests"] += int(row[3] or 0)
        bucket["billed_seconds"] += int(row[4] or 0)
        bucket["charge"] += float(row[5] or 0)
        if include_cost:
            bucket["cost"] += float(row[6] or 0)

    total_charge = sum(item["charge"] for item in buckets.values())
    for unit, _label in BILLING_BREAKDOWN_UNITS:
        item = buckets[unit]
        raw_charge = float(item["charge"])
        item["charge"] = round(float(item["charge"]), 4)
        item["cost"] = round(float(item["cost"]), 4)
        item["share"] = round(max(0.0, min(100.0, raw_charge / total_charge * 100)), 1) if total_charge > 0 else 0.0

    return [buckets[unit] for unit, _label in BILLING_BREAKDOWN_UNITS]


async def _usage_billing_breakdown(
    db: AsyncSession,
    user: User,
    *,
    since: datetime | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    org_id: str | None = None,
    include_cost: bool = False,
) -> list[dict]:
    token_units_expr = func.coalesce(
        func.sum(
            case((
                or_(UsageLog.billing_unit.is_(None), UsageLog.billing_unit.notin_(["request", "second"])),
                UsageLog.total_tokens,
            ), else_=0)
        ),
        0,
    )
    query = (
        select(
            UsageLog.billing_unit,
            func.count(UsageLog.id),
            token_units_expr,
            func.coalesce(func.sum(UsageLog.billed_requests), 0),
            func.coalesce(func.sum(UsageLog.billed_seconds), 0),
            func.coalesce(func.sum(UsageLog.charge), 0),
            func.coalesce(func.sum(UsageLog.cost), 0),
        )
        .group_by(UsageLog.billing_unit)
    )
    if since:
        query = query.where(UsageLog.created_at >= since)
    if start_date:
        query = query.where(UsageLog.created_at >= start_date)
    if end_date:
        query = query.where(UsageLog.created_at < end_date)

    query = _apply_permission_filter(query, user)
    if org_id and is_super_admin(user):
        query = query.where(UsageLog.org_id == org_id)

    rows = (await db.execute(query)).all()
    return _format_billing_breakdown(rows, include_cost=include_cost)


def _parse_logged_response_body(value: str | None):
    if not value:
        return None
    text_value = str(value).strip()
    if not text_value:
        return None
    try:
        return json.loads(text_value)
    except Exception:
        pass
    try:
        parsed = ast.literal_eval(text_value)
        if isinstance(parsed, (dict, list)):
            return parsed
    except Exception:
        return None
    return None


async def _sync_reconciliation_issue_pool(
    db: AsyncSession,
    issue_type: str,
    severity: str,
    issues: list[dict],
) -> list[dict]:
    now = now_shanghai()
    current_keys = {item["issue_key"] for item in issues}

    existing_rows = (
        await db.execute(
            select(ReconciliationIssue).where(ReconciliationIssue.issue_type == issue_type)
        )
    ).scalars().all()
    existing_map = {row.issue_key: row for row in existing_rows}

    for item in issues:
        row = existing_map.get(item["issue_key"])
        if row:
            row.severity = severity
            row.title = item["title"]
            row.detail = item.get("detail")
            row.model_name = item.get("model")
            row.request_id = item.get("request_id")
            row.task_id = item.get("task_id")
            row.channel_name = item.get("channel")
            row.actor_name = item.get("actor")
            row.charge_amount = item.get("charge")
            row.cost_amount = item.get("cost")
            row.profit_amount = item.get("profit")
            row.payload_json = json.dumps(item, ensure_ascii=False)
            row.last_detected_at = now
            if row.status == "resolved":
                row.status = "open"
                row.resolved_at = None
        else:
            row = ReconciliationIssue(
                issue_type=issue_type,
                issue_key=item["issue_key"],
                severity=severity,
                status="open",
                title=item["title"],
                detail=item.get("detail"),
                model_name=item.get("model"),
                request_id=item.get("request_id"),
                task_id=item.get("task_id"),
                channel_name=item.get("channel"),
                actor_name=item.get("actor"),
                charge_amount=item.get("charge"),
                cost_amount=item.get("cost"),
                profit_amount=item.get("profit"),
                payload_json=json.dumps(item, ensure_ascii=False),
                first_detected_at=now,
                last_detected_at=now,
            )
            db.add(row)
            existing_map[item["issue_key"]] = row

    for row in existing_rows:
        if row.issue_key in current_keys:
            continue
        if row.status in {"open", "processing"}:
            row.status = "resolved"
            row.resolved_at = now

    await db.flush()

    out = []
    for item in issues:
        row = existing_map.get(item["issue_key"])
        merged = dict(item)
        if row:
            merged["pool_id"] = row.id
            merged["pool_status"] = row.status
            merged["severity"] = row.severity
            merged["first_detected_at"] = row.first_detected_at.isoformat() if row.first_detected_at else None
            merged["last_detected_at"] = row.last_detected_at.isoformat() if row.last_detected_at else None
            merged["handling_note"] = row.handling_note
            merged["handled_by"] = row.handled_by
            merged["handled_at"] = row.handled_at.isoformat() if row.handled_at else None
        out.append(merged)
    return out


@router.get("/my-stats")
async def my_stats(
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """当前用户维度的统计数据（所有登录用户可用）"""
    now = now_shanghai()
    today_start = datetime(now.year, now.month, now.day)
    month_start = datetime(now.year, now.month, 1)
    range_start = _strip_tz(start_date)
    range_end = _strip_tz(end_date)
    if range_start and range_end and range_end <= range_start:
        raise HTTPException(status_code=400, detail="结束时间必须晚于开始时间")

    def apply_range(query):
        if range_start:
            query = query.where(UsageLog.created_at >= range_start)
        if range_end:
            query = query.where(UsageLog.created_at < range_end)
        return query

    # ── 当前筛选范围统计；未传范围时为累计统计 ──
    total_query = (
        select(
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.prompt_tokens), 0),
            func.coalesce(func.sum(UsageLog.completion_tokens), 0),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.charge), 0),
            func.coalesce(func.sum(case((UsageLog.status == "success", 1), else_=0)), 0),
            func.coalesce(func.sum(case((UsageLog.status.in_(FAILURE_STATUSES), 1), else_=0)), 0),
        )
    )
    total_query = apply_range(total_query)
    total_query = _apply_permission_filter(total_query, user)
    total_row = (await db.execute(total_query)).one()
    success_count = int(total_row[5] or 0)
    failed_count = int(total_row[6] or 0)
    completed_count = success_count + failed_count
    can_view_finance = is_super_admin(user)
    billing_breakdown = await _usage_billing_breakdown(
        db,
        user,
        start_date=range_start,
        end_date=range_end,
        include_cost=can_view_finance,
    )

    # ── 今日统计 ──
    today_query = (
        select(
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.charge), 0),
        )
        .where(UsageLog.created_at >= today_start)
    )
    today_query = _apply_permission_filter(today_query, user)
    today_row = (await db.execute(today_query)).one()

    # ── 本月统计 ──
    month_query = (
        select(
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.charge), 0),
        )
        .where(UsageLog.created_at >= month_start)
    )
    month_query = _apply_permission_filter(month_query, user)
    month_row = (await db.execute(month_query)).one()
    month_billing_breakdown = await _usage_billing_breakdown(
        db,
        user,
        start_date=month_start,
        include_cost=can_view_finance,
    )

    # ── 余额 ──
    balance = user.balance or 0.0
    org_balance = None
    org_quota = None
    org_member_count = None
    active_key_count = None
    org_reminders = []
    user_key_count_result = await db.execute(
        select(func.count(ApiKey.id)).where(ApiKey.user_id == user.id, ApiKey.is_active == True)
    )
    available_key_count = user_key_count_result.scalar() or 0
    available_model_result = await db.execute(
        select(func.count(PublishedModel.id)).where(PublishedModel.is_published == True)
    )
    available_model_count = available_model_result.scalar() or 0
    if user.org_id:
        org_result = await db.execute(
            select(Organization).where(Organization.id == user.org_id)
        )
        org = org_result.scalar_one_or_none()
        if org:
            org_balance = org.balance or 0.0
            org_quota = org.quota or 0.0
            enabled_row = await db.execute(
                select(SystemConfig).where(SystemConfig.key == "alert_low_balance_enabled")
            )
            threshold_row = await db.execute(
                select(SystemConfig).where(SystemConfig.key == "alert_low_balance")
            )
            org_balance_alert_enabled = _system_config_bool(enabled_row.scalar_one_or_none(), True)
            org_balance_threshold = _system_config_float(threshold_row.scalar_one_or_none(), 10.0)
            if org_balance_alert_enabled and org_balance <= org_balance_threshold:
                org_reminders.append({
                    "type": "org_low_balance",
                    "level": "high",
                    "tone": "high",
                    "balance": round(float(org_balance), 2),
                    "threshold": round(float(org_balance_threshold), 2),
                    "to": "/payment",
                })
        # 组织成员数
        member_count_result = await db.execute(
            select(func.count(User.id)).where(User.org_id == user.org_id, User.is_active == True)
        )
        org_member_count = member_count_result.scalar() or 0
        active_key_result = await db.execute(
            select(func.count(ApiKey.id)).where(ApiKey.org_id == user.org_id, ApiKey.is_active == True)
        )
        active_key_count = active_key_result.scalar() or 0

    # ── 趋势：跟随筛选范围；未传范围时按当前可见数据的总体时间展示（最多 366 天） ──
    if range_start:
        trend_start = range_start
    else:
        first_usage_query = select(func.min(UsageLog.created_at))
        first_usage_query = _apply_permission_filter(first_usage_query, user)
        first_usage_at = (await db.execute(first_usage_query)).scalar()
        if first_usage_at:
            trend_start = first_usage_at.replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            trend_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    trend_end = range_end or (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    if (trend_end.date() - trend_start.date()).days > 366:
        trend_start = (trend_end - timedelta(days=366)).replace(hour=0, minute=0, second=0, microsecond=0)
    trend_query = (
        select(
            cast(UsageLog.created_at, Date).label("day"),
            func.count(UsageLog.id).label("requests"),
            func.coalesce(func.sum(UsageLog.total_tokens), 0).label("tokens"),
            func.coalesce(func.sum(UsageLog.charge), 0).label("charge"),
        )
        .where(UsageLog.created_at >= trend_start, UsageLog.created_at < trend_end)
        .group_by(cast(UsageLog.created_at, Date))
        .order_by(cast(UsageLog.created_at, Date))
    )
    trend_query = _apply_permission_filter(trend_query, user)
    trend_result = await db.execute(trend_query)
    trend_rows = trend_result.all()
    date_map = {str(r[0]): r for r in trend_rows}

    trend_days = max((trend_end.date() - trend_start.date()).days, 1)
    daily_trend = []
    for i in range(min(trend_days, 366)):
        d = trend_start.date() + timedelta(days=i)
        key = str(d)
        r = date_map.get(key)
        daily_trend.append({
            "date": key,
            "requests": int(r[1]) if r else 0,
            "tokens": int(r[2]) if r else 0,
            "cost": round(float(r[3]), 4) if r else 0,
        })

    # ── TOP5 模型：跟随筛选范围；未传范围时按全量统计 ──
    top_start = range_start
    top_end = range_end
    top_model_count = func.count(UsageLog.id)
    top_model_charge = func.coalesce(func.sum(UsageLog.charge), 0)
    top_query = (
        select(
            UsageLog.model,
            top_model_count,
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            top_model_charge,
        )
        .group_by(UsageLog.model)
        .order_by(top_model_charge.desc(), top_model_count.desc())
        .limit(5)
    )
    if top_start:
        top_query = top_query.where(UsageLog.created_at >= top_start)
    if top_end:
        top_query = top_query.where(UsageLog.created_at < top_end)
    top_query = _apply_permission_filter(top_query, user)
    top_result = await db.execute(top_query)
    top_models = [
        {
            "model": r[0],
            "requests": int(r[1]),
            "tokens": int(r[2]),
            "charge": round(float(r[3]), 4),
        }
        for r in top_result.all()
    ]

    top_users = []
    if is_org_admin(user) and user.org_id:
        top_user_count = func.count(UsageLog.id)
        top_user_charge = func.coalesce(func.sum(UsageLog.charge), 0)
        top_user_query = (
            select(
                UsageLog.user_id,
                User.username,
                User.email,
                top_user_count,
                top_user_charge,
            )
            .join(User, UsageLog.user_id == User.id, isouter=True)
            .group_by(UsageLog.user_id, User.username, User.email)
            .order_by(top_user_charge.desc(), top_user_count.desc())
            .limit(5)
        )
        if top_start:
            top_user_query = top_user_query.where(UsageLog.created_at >= top_start)
        if top_end:
            top_user_query = top_user_query.where(UsageLog.created_at < top_end)
        top_user_query = _apply_permission_filter(top_user_query, user)
        top_user_result = await db.execute(top_user_query)
        top_users = [
            {
                "user_id": r[0],
                "username": r[1] or r[2] or "-",
                "requests": int(r[3]),
                "charge": round(float(r[4]), 4),
            }
            for r in top_user_result.all()
        ]

    result = {
        "total_requests": int(total_row[0]),
        "total_prompt_tokens": int(total_row[1]),
        "total_completion_tokens": int(total_row[2]),
        "total_tokens": int(total_row[3]),
        "total_charge": round(float(total_row[4]), 4),
        "success_count": success_count,
        "failed_count": failed_count,
        "success_rate": round(success_count / completed_count, 4) if completed_count > 0 else 0.0,
        "today_requests": int(today_row[0]),
        "today_tokens": int(today_row[1]),
        "today_cost": round(float(today_row[2]), 4),
        "month_requests": int(month_row[0]),
        "month_tokens": int(month_row[1]),
        "month_cost": round(float(month_row[2]), 4),
        "billing_breakdown": billing_breakdown,
        "month_billing_breakdown": month_billing_breakdown,
        "balance": round(balance, 2),
        "daily_trend": daily_trend,
        "top_models": top_models,
        "top_users": top_users,
        "available_key_count": int(available_key_count),
        "available_model_count": int(available_model_count),
        "org_reminders": org_reminders,
    }
    if org_balance is not None:
        result["org_balance"] = round(org_balance, 2)
    if org_quota is not None:
        result["org_quota"] = round(org_quota, 2)
    if org_member_count is not None:
        result["org_member_count"] = org_member_count
    if active_key_count is not None:
        result["active_key_count"] = active_key_count

    return result


@router.get("/usage", response_model=list[UsageResponse])
async def list_usage(
    api_key_id: str | None = None,
    user_id: str | None = None,
    org_id: str | None = None,
    model: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    # 高级筛选参数 (Feature 2)
    search: str | None = None,
    status_filter: str | None = None,
    model_filter: str | None = None,
    min_tokens: int | None = None,
    max_tokens: int | None = None,
    min_cost: float | None = None,
    max_cost: float | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(UsageLog).order_by(UsageLog.created_at.desc())
    query = _apply_permission_filter(query, user)

    query = _apply_usage_scope_filters(query, user, user_id, org_id)
    if api_key_id:
        query = query.where(UsageLog.api_key_id == api_key_id)
    if model:
        query = query.where(UsageLog.model == model)
    if start_date:
        query = query.where(UsageLog.created_at >= _strip_tz(start_date))
    if end_date:
        query = query.where(UsageLog.created_at <= _strip_tz(end_date))

    # 高级筛选 (Feature 2)
    if search:
        search_pattern = f"%{search}%"
        query = query.where(
            or_(
                UsageLog.model.like(search_pattern),
                UsageLog.error_message.like(search_pattern),
                UsageLog.request_id.like(search_pattern),
            )
        )
    query = _apply_usage_status_filter(query, status_filter)
    if model_filter:
        query = query.where(UsageLog.model == model_filter)
    if min_tokens is not None:
        query = query.where(UsageLog.total_tokens >= min_tokens)
    if max_tokens is not None:
        query = query.where(UsageLog.total_tokens <= max_tokens)
    if min_cost is not None:
        query = query.where(UsageLog.charge >= min_cost)
    if max_cost is not None:
        query = query.where(UsageLog.charge <= max_cost)

    # 计算总数
    count_query = select(func.count()).select_from(query.subquery())
    total_count = (await db.execute(count_query)).scalar() or 0

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()

    # 批量查询关联的 username、key_name 和仅管理员可见的实际渠道名
    key_ids = list({log.api_key_id for log in logs})
    user_ids = list({log.user_id for log in logs})
    request_ids = [log.request_id for log in logs if log.request_id]
    can_view_internal = is_super_admin(user)
    key_map: dict[str, str] = {}
    user_map: dict[str, str] = {}
    channel_map: dict[str, str] = {}
    task_map: dict[str, AsyncTask] = {}
    task_error_map: dict[str, TaskErrorLog] = {}
    refund_request_ids: set[str] = set()
    refund_amount_map: dict[str, float] = {}
    if key_ids:
        kr = await db.execute(select(ApiKey.id, ApiKey.name).where(ApiKey.id.in_(key_ids)))
        key_map = {row[0]: row[1] for row in kr.all()}
    if user_ids:
        ur = await db.execute(select(User.id, User.username).where(User.id.in_(user_ids)))
        user_map = {row[0]: row[1] for row in ur.all()}
    if request_ids:
        task_rows = (
            await db.execute(
                select(AsyncTask)
                .where(AsyncTask.request_id.in_(request_ids))
                .order_by(AsyncTask.created_at.desc())
            )
        ).scalars().all()
        for task in task_rows:
            task_map.setdefault(task.request_id, task)

        task_error_rows = (
            await db.execute(
                select(TaskErrorLog)
                .where(TaskErrorLog.request_id.in_(request_ids))
                .order_by(TaskErrorLog.created_at.desc())
            )
        ).scalars().all()
        for row in task_error_rows:
            if row.request_id:
                task_error_map.setdefault(row.request_id, row)

        refund_rows = await db.execute(
            select(
                BalanceAdjustment.request_id,
                func.coalesce(func.sum(BalanceAdjustment.amount), 0.0),
            ).where(
                BalanceAdjustment.request_id.in_(request_ids),
                BalanceAdjustment.adjustment_type == "refund",
            )
            .group_by(BalanceAdjustment.request_id)
        )
        refund_rows_all = refund_rows.all()
        refund_request_ids = {row[0] for row in refund_rows_all if row[0]}
        refund_amount_map = {row[0]: float(row[1] or 0.0) for row in refund_rows_all if row[0]}

    if can_view_internal:
        channel_ids = {log.channel_id for log in logs if log.channel_id}
        channel_ids.update({task.channel_id for task in task_map.values() if task.channel_id})
        if channel_ids:
            channel_rows = await db.execute(select(Channel.id, Channel.name).where(Channel.id.in_(list(channel_ids))))
            channel_map = {row[0]: row[1] for row in channel_rows.all()}

    rows = []
    for log in logs:
        task = task_map.get(log.request_id)
        task_error = task_error_map.get(log.request_id)
        actual_channel_name = None
        if can_view_internal:
            actual_channel_name = channel_map.get(log.channel_id)
            if not actual_channel_name and task:
                actual_channel_name = channel_map.get(task.channel_id)
        failure_stage = None
        refund_status = None
        result_summary = None
        if log.status != "success":
            if task_error and task_error.stage:
                stage_map = {"submit": "提交失败", "poll": "轮询失败", "runtime": "执行失败"}
                failure_stage = stage_map.get(task_error.stage, task_error.stage)
            elif task and task.task_type == "video":
                failure_stage = "轮询失败"
            elif log.status == "timeout":
                failure_stage = "请求超时"
            else:
                failure_stage = "请求失败"

            charged_amount = float(log.charge or 0.0)
            refunded = bool(
                getattr(task, "refunded_at", None)
                or log.request_id in refund_request_ids
            )
            refund_required = bool(
                task
                and task.task_type == "video"
                and task.status in {"failed", "cancelled"}
            )
            if charged_amount <= 0:
                refund_status = "未收费"
            elif refunded:
                refund_status = "已退款"
            elif refund_required:
                refund_status = "待退款"
            else:
                refund_status = "未收费"

            if task:
                result_map = {
                    "success": "已完成",
                    "failed": "已失败",
                    "cancelled": "已取消",
                    "running": "仍在执行",
                    "pending": "等待执行",
                }
                result_summary = result_map.get(task.status, task.status)
            elif log.status == "timeout":
                result_summary = "已超时"
            else:
                result_summary = "未生成结果"

        refund_amount = 0.0
        if task and getattr(task, "refund_amount", None):
            refund_amount = float(task.refund_amount or 0.0)
        elif log.request_id:
            refund_amount = float(refund_amount_map.get(log.request_id, 0.0))

        rows.append({
            "id": log.id,
            "request_id": log.request_id,
            "model": log.model,
            "upstream_model": log.upstream_model if can_view_internal else None,
            "actual_channel_name": actual_channel_name,
            "request_type": log.request_type,
            "prompt_tokens": log.prompt_tokens,
            "completion_tokens": log.completion_tokens,
            "total_tokens": log.total_tokens,
            "cost": log.cost if can_view_internal else 0.0,
            "charge": log.charge,
            "status": log.status,
            "latency_ms": log.latency_ms,
            "ttft_ms": log.ttft_ms,
            "is_stream": log.is_stream,
            "error_message": log.error_message,
            "request_body": log.request_body if is_super_admin(user) else None,
            "response_body": log.response_body if is_super_admin(user) else None,
            "created_at": log.created_at,
            "username": user_map.get(log.user_id),
            "key_name": key_map.get(log.api_key_id),
            "charge_source": log.charge_source,
            "failure_stage": failure_stage,
            "refund_status": refund_status,
            "refund_amount": round(refund_amount, 6),
            "result_summary": result_summary,
            "billing_unit": log.billing_unit,
            "pricing_mode_snapshot": log.pricing_mode_snapshot if can_view_internal else None,
            "cost_input_snapshot": log.cost_input_snapshot if can_view_internal else None,
            "cost_output_snapshot": log.cost_output_snapshot if can_view_internal else None,
            "cost_cache_creation_snapshot": log.cost_cache_creation_snapshot if can_view_internal else None,
            "cost_cache_read_snapshot": log.cost_cache_read_snapshot if can_view_internal else None,
            "cost_per_request_snapshot": log.cost_per_request_snapshot if can_view_internal else None,
            "cost_per_second_snapshot": log.cost_per_second_snapshot if can_view_internal else None,
            "cap_input_snapshot": log.cap_input_snapshot if can_view_internal else None,
            "cap_output_snapshot": log.cap_output_snapshot if can_view_internal else None,
            "cap_cache_creation_snapshot": log.cap_cache_creation_snapshot if can_view_internal else None,
            "cap_cache_read_snapshot": log.cap_cache_read_snapshot if can_view_internal else None,
            "cap_per_request_snapshot": log.cap_per_request_snapshot if can_view_internal else None,
            "cap_per_second_snapshot": log.cap_per_second_snapshot if can_view_internal else None,
            "sale_input_snapshot": log.sale_input_snapshot if can_view_internal else None,
            "sale_output_snapshot": log.sale_output_snapshot if can_view_internal else None,
            "sale_cache_creation_snapshot": log.sale_cache_creation_snapshot if can_view_internal else None,
            "sale_cache_read_snapshot": log.sale_cache_read_snapshot if can_view_internal else None,
            "sale_per_request_snapshot": log.sale_per_request_snapshot if can_view_internal else None,
            "sale_per_second_snapshot": log.sale_per_second_snapshot if can_view_internal else None,
            "markup_ratio_snapshot": log.markup_ratio_snapshot if can_view_internal else None,
            "cache_creation_tokens": log.cache_creation_tokens,
            "cache_read_tokens": log.cache_read_tokens,
            "billed_requests": log.billed_requests,
            "billed_seconds": log.billed_seconds,
        })
    return rows


@router.get("/usage/count")
async def usage_count(
    api_key_id: str | None = None,
    user_id: str | None = None,
    org_id: str | None = None,
    model: str | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    search: str | None = None,
    status_filter: str | None = None,
    model_filter: str | None = None,
    min_tokens: int | None = None,
    max_tokens: int | None = None,
    min_cost: float | None = None,
    max_cost: float | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取用量记录总数（用于前端分页）"""
    query = select(func.count(UsageLog.id))
    query = _apply_permission_filter(query, user)
    query = _apply_usage_scope_filters(query, user, user_id, org_id)

    if api_key_id:
        query = query.where(UsageLog.api_key_id == api_key_id)
    if model:
        query = query.where(UsageLog.model == model)
    if start_date:
        query = query.where(UsageLog.created_at >= _strip_tz(start_date))
    if end_date:
        query = query.where(UsageLog.created_at <= _strip_tz(end_date))
    if search:
        search_pattern = f"%{search}%"
        query = query.where(
            or_(
                UsageLog.model.like(search_pattern),
                UsageLog.error_message.like(search_pattern),
                UsageLog.request_id.like(search_pattern),
            )
        )
    query = _apply_usage_status_filter(query, status_filter)
    if model_filter:
        query = query.where(UsageLog.model == model_filter)
    if min_tokens is not None:
        query = query.where(UsageLog.total_tokens >= min_tokens)
    if max_tokens is not None:
        query = query.where(UsageLog.total_tokens <= max_tokens)
    if min_cost is not None:
        query = query.where(UsageLog.charge >= min_cost)
    if max_cost is not None:
        query = query.where(UsageLog.charge <= max_cost)

    total = (await db.execute(query)).scalar() or 0
    return {"total": total}


@router.get("/usage/models")
async def usage_models(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取可用模型列表（用于筛选下拉）"""
    query = select(UsageLog.model).distinct().order_by(UsageLog.model)
    query = _apply_permission_filter(query, user)
    result = await db.execute(query)
    return [r[0] for r in result.all()]


@router.get("/usage/{usage_id}/detail")
async def usage_detail(
    usage_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取单条用量记录详情（含请求/响应体）- 仅 super_admin 可见请求体"""
    query = select(UsageLog).where(UsageLog.id == usage_id)
    query = _apply_permission_filter(query, user)
    result = await db.execute(query)
    log = result.scalar_one_or_none()
    if not log:
        raise HTTPException(404, "记录不存在")

    actual_channel_name = None
    if is_super_admin(user) and log.channel_id:
        channel_row = await db.execute(select(Channel.name).where(Channel.id == log.channel_id))
        actual_channel_name = channel_row.scalar_one_or_none()

    data = {
        "id": log.id,
        "request_id": log.request_id,
        "api_key_id": log.api_key_id,
        "user_id": log.user_id,
        "org_id": log.org_id,
        "channel_id": log.channel_id if is_super_admin(user) else None,
        "actual_channel_name": actual_channel_name,
        "model": log.model,
        "upstream_model": log.upstream_model if is_super_admin(user) else None,
        "request_type": log.request_type,
        "prompt_tokens": log.prompt_tokens,
        "completion_tokens": log.completion_tokens,
        "total_tokens": log.total_tokens,
        "cost": log.cost if is_super_admin(user) else 0.0,
        "charge": log.charge,
        "status": log.status,
        "latency_ms": log.latency_ms,
        "ttft_ms": log.ttft_ms,
        "is_stream": log.is_stream,
        "error_message": log.error_message,
        "billing_unit": log.billing_unit,
        "failure_stage": None,
        "refund_status": None,
        "refund_amount": 0.0,
        "result_summary": None,
        "pricing_mode_snapshot": log.pricing_mode_snapshot if is_super_admin(user) else None,
        "cost_input_snapshot": log.cost_input_snapshot if is_super_admin(user) else None,
        "cost_output_snapshot": log.cost_output_snapshot if is_super_admin(user) else None,
        "cost_cache_creation_snapshot": log.cost_cache_creation_snapshot if is_super_admin(user) else None,
        "cost_cache_read_snapshot": log.cost_cache_read_snapshot if is_super_admin(user) else None,
        "cost_per_request_snapshot": log.cost_per_request_snapshot if is_super_admin(user) else None,
        "cost_per_second_snapshot": log.cost_per_second_snapshot if is_super_admin(user) else None,
        "cap_input_snapshot": log.cap_input_snapshot if is_super_admin(user) else None,
        "cap_output_snapshot": log.cap_output_snapshot if is_super_admin(user) else None,
        "cap_cache_creation_snapshot": log.cap_cache_creation_snapshot if is_super_admin(user) else None,
        "cap_cache_read_snapshot": log.cap_cache_read_snapshot if is_super_admin(user) else None,
        "cap_per_request_snapshot": log.cap_per_request_snapshot if is_super_admin(user) else None,
        "cap_per_second_snapshot": log.cap_per_second_snapshot if is_super_admin(user) else None,
        "sale_input_snapshot": log.sale_input_snapshot if is_super_admin(user) else None,
        "sale_output_snapshot": log.sale_output_snapshot if is_super_admin(user) else None,
        "sale_cache_creation_snapshot": log.sale_cache_creation_snapshot if is_super_admin(user) else None,
        "sale_cache_read_snapshot": log.sale_cache_read_snapshot if is_super_admin(user) else None,
        "sale_per_request_snapshot": log.sale_per_request_snapshot if is_super_admin(user) else None,
        "sale_per_second_snapshot": log.sale_per_second_snapshot if is_super_admin(user) else None,
        "markup_ratio_snapshot": log.markup_ratio_snapshot if is_super_admin(user) else None,
        "cache_creation_tokens": log.cache_creation_tokens,
        "cache_read_tokens": log.cache_read_tokens,
        "billed_requests": log.billed_requests,
        "billed_seconds": log.billed_seconds,
        "created_at": log.created_at.isoformat() if log.created_at else None,
        "task_events": [],
    }

    # 仅 super_admin 可查看请求/响应体
    if is_super_admin(user):
        data["request_body"] = log.request_body
        data["response_body"] = log.response_body
    else:
        data["request_body"] = None
        data["response_body"] = None

    if log.request_id:
        task_event_rows = (
            await db.execute(
                select(TaskErrorLog)
                .where(TaskErrorLog.request_id == log.request_id)
                .order_by(TaskErrorLog.created_at.desc())
                .limit(10)
            )
        ).scalars().all()
        stage_map = {
            "submit": "提交失败",
            "poll": "轮询失败",
            "poll_retry": "轮询重试",
            "runtime": "执行失败",
        }
        data["task_events"] = [
            {
                "id": row.id,
                "stage": row.stage,
                "stage_label": stage_map.get(row.stage, row.stage),
                "error_code": row.error_code,
                "error_message": row.error_message,
                "detail_json": row.detail_json,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in task_event_rows
        ]

    return data


@router.get("/usage/by-request/{request_id}")
async def usage_by_request_id(
    request_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """按 request_id 查询单条用量记录，供 Playground 与日志对齐"""
    query = (
        select(UsageLog)
        .where(UsageLog.request_id == request_id)
        .order_by(UsageLog.created_at.desc())
    )
    query = _apply_permission_filter(query, user)
    result = await db.execute(query)
    log = result.scalars().first()
    if not log:
        raise HTTPException(404, "记录不存在")

    data = {
        "id": log.id,
        "request_id": log.request_id,
        "model": log.model,
        "upstream_model": log.upstream_model if is_super_admin(user) else None,
        "request_type": log.request_type,
        "prompt_tokens": log.prompt_tokens,
        "completion_tokens": log.completion_tokens,
        "total_tokens": log.total_tokens,
        "cost": log.cost if is_super_admin(user) else 0.0,
        "charge": log.charge,
        "status": log.status,
        "latency_ms": log.latency_ms,
        "ttft_ms": log.ttft_ms,
        "billing_unit": log.billing_unit,
        "pricing_mode_snapshot": log.pricing_mode_snapshot if is_super_admin(user) else None,
        "cost_input_snapshot": log.cost_input_snapshot if is_super_admin(user) else None,
        "cost_output_snapshot": log.cost_output_snapshot if is_super_admin(user) else None,
        "cost_cache_creation_snapshot": log.cost_cache_creation_snapshot if is_super_admin(user) else None,
        "cost_cache_read_snapshot": log.cost_cache_read_snapshot if is_super_admin(user) else None,
        "cost_per_request_snapshot": log.cost_per_request_snapshot if is_super_admin(user) else None,
        "cost_per_second_snapshot": log.cost_per_second_snapshot if is_super_admin(user) else None,
        "sale_input_snapshot": log.sale_input_snapshot if is_super_admin(user) else None,
        "sale_output_snapshot": log.sale_output_snapshot if is_super_admin(user) else None,
        "sale_cache_creation_snapshot": log.sale_cache_creation_snapshot if is_super_admin(user) else None,
        "sale_cache_read_snapshot": log.sale_cache_read_snapshot if is_super_admin(user) else None,
        "sale_per_request_snapshot": log.sale_per_request_snapshot if is_super_admin(user) else None,
        "sale_per_second_snapshot": log.sale_per_second_snapshot if is_super_admin(user) else None,
        "cache_creation_tokens": log.cache_creation_tokens,
        "cache_read_tokens": log.cache_read_tokens,
        "billed_requests": log.billed_requests,
        "billed_seconds": log.billed_seconds,
        "error_message": log.error_message,
        "created_at": log.created_at.isoformat() if log.created_at else None,
    }
    if log.request_type in {"image", "video"}:
        data["response_body_json"] = _parse_logged_response_body(log.response_body)
    return data


@router.get("/summary")
async def usage_summary(
    org_id: str | None = None,
    user_id: str | None = None,
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    range_start, range_end, period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    success_case = case((UsageLog.status == "success", 1), else_=0)
    failed_case = case((UsageLog.status.in_(["error", "timeout"]), 1), else_=0)
    running_case = case((UsageLog.status == "running", 1), else_=0)
    avg_ttft_expr = func.avg(
        case(
            (
                and_(UsageLog.request_type == "chat", UsageLog.status == "success"),
                func.coalesce(UsageLog.ttft_ms, UsageLog.latency_ms),
            ),
            else_=None,
        )
    )
    avg_latency_expr = func.avg(
        case(
            (UsageLog.status == "success", UsageLog.latency_ms),
            else_=None,
        )
    )
    base = select(
        func.count(UsageLog.id),
        # token 统计排除非 token 计费的记录（视频等模型的虚假 token 不计入）
        func.coalesce(func.sum(
            case((UsageLog.billing_unit.notin_(["request", "second"]), UsageLog.total_tokens), else_=0)
        ), 0),
        func.coalesce(func.sum(success_case), 0),
        func.coalesce(func.sum(failed_case), 0),
        func.coalesce(func.sum(running_case), 0),
        func.coalesce(avg_latency_expr, 0),
        func.coalesce(func.sum(UsageLog.cost), 0),
        func.coalesce(func.sum(UsageLog.charge), 0),
        func.coalesce(avg_ttft_expr, 0),
        # 按次计费的请求数
        func.sum(case((UsageLog.billing_unit == "request", 1), else_=0)),
    )

    if range_start:
        base = base.where(UsageLog.created_at >= range_start)
    if range_end:
        base = base.where(UsageLog.created_at < range_end)

    base = _apply_permission_filter(base, user)
    base = _apply_usage_scope_filters(base, user, user_id, org_id)

    result = await db.execute(base)
    row = result.one()
    success_count = int(row[2] or 0)
    failed_count = int(row[3] or 0)
    running_count = int(row[4] or 0)
    completed_count = success_count + failed_count
    success_rate = round(success_count / completed_count, 4) if completed_count > 0 else 0.0
    can_view_finance = is_super_admin(user)
    billing_breakdown = await _usage_billing_breakdown(
        db,
        user,
        start_date=range_start,
        end_date=range_end,
        org_id=org_id,
        include_cost=can_view_finance,
    )
    media_task_query = select(func.count(AsyncTask.id)).where(
        AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
        AsyncTask.status.in_(ACTIVE_MEDIA_STATUSES),
    )
    if is_super_admin(user) and org_id:
        media_task_query = media_task_query.join(User, AsyncTask.user_id == User.id).where(User.org_id == org_id)
    elif is_org_admin(user) and user.org_id:
        media_task_query = media_task_query.join(User, AsyncTask.user_id == User.id).where(User.org_id == user.org_id)
    elif not is_super_admin(user):
        media_task_query = media_task_query.where(AsyncTask.user_id == user.id)
    active_media_task_count = int((await db.execute(media_task_query)).scalar() or 0)

    return {
        "total_requests": row[0],
        "total_tokens": int(row[1]),
        "success_count": success_count,
        "failed_count": failed_count,
        "running_count": running_count,
        "active_media_task_count": active_media_task_count,
        "success_rate": success_rate,
        "avg_latency_ms": round(float(row[5]), 1),
        "total_cost": round(float(row[6]), 4) if can_view_finance else 0.0,
        "total_charge": round(float(row[7]), 4) if can_view_finance else 0.0,
        "avg_ttft_ms": round(float(row[8]), 1) if can_view_finance else 0.0,
        "per_request_calls": int(row[9] or 0),
        "billing_breakdown": billing_breakdown,
        "period": period,
    }


@router.get("/summary/by-model")
async def usage_by_model(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    org_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    range_start, range_end, _period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    base = (
        select(
            UsageLog.model,
            func.count(UsageLog.id),
            _token_sum_expr(),
            func.coalesce(func.sum(UsageLog.charge), 0),
        )
        .group_by(UsageLog.model)
        .order_by(func.sum(UsageLog.charge).desc())
    )
    if range_start:
        base = base.where(UsageLog.created_at >= range_start)
    if range_end:
        base = base.where(UsageLog.created_at < range_end)

    base = _apply_permission_filter(base, user)
    if org_id and is_super_admin(user):
        base = base.where(UsageLog.org_id == org_id)

    result = await db.execute(base)
    return [
        {"model": r[0], "requests": r[1], "tokens": int(r[2]), "charge": round(float(r[3]), 4)}
        for r in result.all()
    ]


@router.get("/summary/by-channel")
async def usage_by_channel(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """按渠道汇总(仅super_admin)"""
    if not is_super_admin(user):
        return []

    range_start, range_end, _period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    from app.models.channel import Channel

    query = (
        select(
            Channel.name,
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.cost), 0),
            func.coalesce(func.sum(UsageLog.charge), 0),
            func.avg(UsageLog.latency_ms),
        )
        .join(Channel, UsageLog.channel_id == Channel.id)
        .group_by(Channel.name)
        .order_by(func.count(UsageLog.id).desc())
    )
    if range_start:
        query = query.where(UsageLog.created_at >= range_start)
    if range_end:
        query = query.where(UsageLog.created_at < range_end)

    result = await db.execute(query)
    return [
        {
            "channel": r[0], "requests": r[1], "tokens": int(r[2]),
            "cost": round(float(r[3]), 4), "charge": round(float(r[4]), 4),
            "avg_latency_ms": int(r[5] or 0),
        }
        for r in result.all()
    ]


@router.get("/summary/by-org")
async def usage_by_org(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """按组织汇总消耗（仅 super_admin），无组织用户归入「个人用户」虚拟组"""
    if not is_super_admin(user):
        raise HTTPException(status_code=403, detail="仅超级管理员可查看组织汇总")

    range_start, range_end, _period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    query = (
        select(
            UsageLog.org_id,
            Organization.name,
            func.count(UsageLog.id),
            _token_sum_expr(),
            func.coalesce(func.sum(UsageLog.charge), 0),
            func.coalesce(func.sum(UsageLog.cost), 0),
        )
        .join(Organization, UsageLog.org_id == Organization.id, isouter=True)
        .group_by(UsageLog.org_id, Organization.name)
        .order_by(func.sum(UsageLog.charge).desc())
        .limit(limit)
    )
    if range_start:
        query = query.where(UsageLog.created_at >= range_start)
    if range_end:
        query = query.where(UsageLog.created_at < range_end)

    result = await db.execute(query)
    rows = []
    for r in result.all():
        if r[0] is None:
            org_name = "个人用户"
        else:
            org_name = r[1] or "未知组织"
        rows.append({
            "org_id": r[0],
            "org_name": org_name,
            "requests": int(r[2]),
            "tokens": int(r[3]),
            "charge": round(float(r[4]), 4),
            "cost": round(float(r[5]), 4),
        })
    return rows


@router.get("/summary/by-user")
async def usage_by_user(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    org_id: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """按用户汇总消耗：super_admin 可全局或按组织（org_id=personal 表示无组织用户）；
    org_admin 强制限定本组织；普通用户无权访问"""
    if is_super_admin(user):
        target_org = org_id
    elif is_org_admin(user) and user.org_id:
        target_org = user.org_id
    else:
        raise HTTPException(status_code=403, detail="无权查看用户汇总")

    range_start, range_end, _period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    query = (
        select(
            UsageLog.user_id,
            User.username,
            User.email,
            UsageLog.org_id,
            Organization.name,
            func.count(UsageLog.id),
            _token_sum_expr(),
            func.coalesce(func.sum(UsageLog.charge), 0),
        )
        .join(User, UsageLog.user_id == User.id, isouter=True)
        .join(Organization, UsageLog.org_id == Organization.id, isouter=True)
        .group_by(UsageLog.user_id, User.username, User.email, UsageLog.org_id, Organization.name)
        .order_by(func.sum(UsageLog.charge).desc())
        .limit(limit)
    )
    # 软删除用户保留历史用量，但不再出现在成员消耗排行中。
    query = query.where(func.coalesce(User.group, "") != "deleted")
    if range_start:
        query = query.where(UsageLog.created_at >= range_start)
    if range_end:
        query = query.where(UsageLog.created_at < range_end)
    if target_org == "personal":
        query = query.where(UsageLog.org_id.is_(None))
    elif target_org:
        query = query.where(UsageLog.org_id == target_org)

    result = await db.execute(query)
    rows = []
    for r in result.all():
        rows.append({
            "user_id": r[0],
            "username": r[1] or r[2] or "-",
            "org_id": r[3],
            "org_name": r[4] or ("个人用户" if r[3] is None else "未知组织"),
            "requests": int(r[5]),
            "tokens": int(r[6]),
            "charge": round(float(r[7]), 4),
        })
    return rows
@router.get("/trend")
async def usage_trend(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    granularity: str = Query("day"),
    org_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """用量趋势（含 TTFT），granularity 支持 day/week/month；
    super_admin 可传 org_id 过滤（personal 表示无组织用户）"""
    granularity = (granularity or "day").strip().lower()
    if granularity not in TREND_GRANULARITIES:
        raise HTTPException(status_code=422, detail="granularity must be day, week or month")

    range_start, range_end, _period, day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    bucket_expr = _trend_bucket_expr(granularity, dialect_name)
    query = (
        select(
            bucket_expr.label("bucket"),
            func.count(UsageLog.id).label("requests"),
            _token_sum_expr().label("tokens"),
            func.coalesce(func.sum(UsageLog.charge), 0).label("charge"),
            func.coalesce(func.sum(UsageLog.cost), 0).label("cost"),
            func.coalesce(func.avg(UsageLog.ttft_ms), 0).label("avg_ttft_ms"),
        )
        .group_by(bucket_expr)
        .order_by(bucket_expr)
    )
    if range_start:
        query = query.where(UsageLog.created_at >= range_start)
    if range_end:
        query = query.where(UsageLog.created_at < range_end)
    query = _apply_permission_filter(query, user)
    if org_id and is_super_admin(user):
        if org_id == "personal":
            query = query.where(UsageLog.org_id.is_(None))
        else:
            query = query.where(UsageLog.org_id == org_id)

    result = await db.execute(query)
    rows = result.all()

    # 统一解析桶起点（day 粒度在 SQLite 下是字符串），再填充缺失时段为 0
    date_map: dict[str, tuple] = {}
    parsed_rows: list[tuple] = []
    for r in rows:
        bucket_date = _bucket_to_date(r[0], granularity)
        if bucket_date is None:
            continue
        parsed_row = (bucket_date, *r[1:])
        parsed_rows.append(parsed_row)
        date_map[bucket_date.isoformat()] = parsed_row

    if granularity == "day":
        dates = _range_dates(parsed_rows, range_start=range_start, range_end=range_end, day_count=day_count)
    else:
        dates = _generate_trend_buckets(
            granularity,
            [r[0] for r in parsed_rows],
            range_start,
            range_end,
        )

    out = []
    for d in dates:
        key = str(d)
        r = date_map.get(key)
        out.append({
            "date": key,
            "requests": int(r[1]) if r else 0,
            "tokens": int(r[2]) if r else 0,
            "charge": round(float(r[3]), 4) if r else 0,
            "cost": round(float(r[4]), 4) if r else 0,
            "avg_ttft_ms": round(float(r[5]), 1) if r else 0,
        })
    return out


@router.get("/channel-costs/summary")
async def channel_cost_summary(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not is_super_admin(user):
        raise HTTPException(status_code=403, detail="仅超级管理员可查看渠道成本汇总")

    range_start, range_end, _period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    query = (
        select(
            Channel.id,
            Channel.name,
            Channel.provider,
            func.count(ChannelCostLog.id),
            func.coalesce(func.sum(ChannelCostLog.cost_amount), 0.0),
            func.coalesce(func.sum(case((ChannelCostLog.status == "estimated", ChannelCostLog.cost_amount), else_=0.0)), 0.0),
            func.coalesce(func.sum(case((ChannelCostLog.status == "confirmed", ChannelCostLog.cost_amount), else_=0.0)), 0.0),
            func.coalesce(func.sum(case((ChannelCostLog.status == "reversed", ChannelCostLog.cost_amount), else_=0.0)), 0.0),
        )
        .join(Channel, ChannelCostLog.channel_id == Channel.id)
        .group_by(Channel.id, Channel.name, Channel.provider)
        .order_by(func.coalesce(func.sum(ChannelCostLog.cost_amount), 0.0).desc())
    )
    if range_start:
        query = query.where(ChannelCostLog.created_at >= range_start)
    if range_end:
        query = query.where(ChannelCostLog.created_at < range_end)

    result = await db.execute(query)

    return [
        {
            "channel_id": row[0],
            "channel_name": row[1],
            "provider": row[2],
            "records": int(row[3] or 0),
            "total_cost": round(float(row[4] or 0.0), 6),
            "estimated_cost": round(float(row[5] or 0.0), 6),
            "confirmed_cost": round(float(row[6] or 0.0), 6),
            "reversed_cost": round(float(row[7] or 0.0), 6),
        }
        for row in result.all()
    ]

async def _run_reconciliation_analysis(
    db: AsyncSession,
    days: int | str | None = None,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
):
    """异常对账扫描：抓最关键的收费/渠道成本/长任务状态不一致问题"""
    range_start, range_end, period, day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=30,
        max_days=365,
    )

    usage_query = (
        select(
            UsageLog.id,
            UsageLog.request_id,
            UsageLog.model,
            UsageLog.user_id,
            UsageLog.org_id,
            UsageLog.charge,
            UsageLog.cost,
            UsageLog.status,
            UsageLog.created_at,
        )
        .order_by(UsageLog.created_at.desc())
    )
    if range_start:
        usage_query = usage_query.where(UsageLog.created_at >= range_start)
    if range_end:
        usage_query = usage_query.where(UsageLog.created_at < range_end)
    usage_rows = (await db.execute(usage_query)).all()

    confirmed_cost_query = (
        select(
            ChannelCostLog.request_id,
            ChannelCostLog.channel_id,
            Channel.name,
            func.coalesce(func.sum(ChannelCostLog.cost_amount), 0.0),
        )
        .join(Channel, ChannelCostLog.channel_id == Channel.id)
        .where(ChannelCostLog.status == "confirmed")
        .group_by(ChannelCostLog.request_id, ChannelCostLog.channel_id, Channel.name)
    )
    if range_start:
        confirmed_cost_query = confirmed_cost_query.where(ChannelCostLog.created_at >= range_start)
    if range_end:
        confirmed_cost_query = confirmed_cost_query.where(ChannelCostLog.created_at < range_end)
    confirmed_cost_rows = (await db.execute(confirmed_cost_query)).all()

    task_query = (
        select(
            AsyncTask.id,
            AsyncTask.request_id,
            AsyncTask.task_type,
            AsyncTask.model_name,
            AsyncTask.status,
            AsyncTask.error_message,
            AsyncTask.created_at,
            AsyncTask.charge,
            AsyncTask.cost,
            AsyncTask.refunded_at,
            AsyncTask.refund_amount,
            ChannelCostLog.id,
            ChannelCostLog.status,
            ChannelCostLog.cost_amount,
            Channel.name,
        )
        .outerjoin(ChannelCostLog, AsyncTask.channel_cost_log_id == ChannelCostLog.id)
        .outerjoin(Channel, AsyncTask.channel_id == Channel.id)
        .order_by(AsyncTask.created_at.desc())
    )
    if range_start:
        task_query = task_query.where(AsyncTask.created_at >= range_start)
    if range_end:
        task_query = task_query.where(AsyncTask.created_at < range_end)
    task_rows = (await db.execute(task_query)).all()

    refund_query = (
        select(
            BalanceAdjustment.task_id,
            BalanceAdjustment.request_id,
            func.coalesce(func.sum(BalanceAdjustment.amount), 0.0),
        )
        .where(
            BalanceAdjustment.adjustment_type == "refund",
            BalanceAdjustment.status == "applied",
        )
        .group_by(BalanceAdjustment.task_id, BalanceAdjustment.request_id)
    )
    if range_start:
        refund_query = refund_query.where(BalanceAdjustment.created_at >= range_start)
    if range_end:
        refund_query = refund_query.where(BalanceAdjustment.created_at < range_end)
    refund_rows = (await db.execute(refund_query)).all()

    user_rows = (
        await db.execute(
            select(User.id, User.username)
        )
    ).all()
    org_rows = (
        await db.execute(
            select(Organization.id, Organization.name)
        )
    ).all()

    user_map = {row[0]: row[1] for row in user_rows}
    org_map = {row[0]: row[1] for row in org_rows}
    refund_by_task: dict[str, float] = {}
    refund_by_request: dict[str, float] = {}
    for task_id, request_id, amount in refund_rows:
        refund_amount = float(amount or 0.0)
        if task_id:
            refund_by_task[task_id] = refund_by_task.get(task_id, 0.0) + refund_amount
        if request_id:
            refund_by_request[request_id] = refund_by_request.get(request_id, 0.0) + refund_amount

    request_confirmed_cost_map: dict[str, float] = {}
    request_channels_map: dict[str, list[str]] = {}
    for request_id, _channel_id, channel_name, total_cost in confirmed_cost_rows:
        if not request_id:
            continue
        request_confirmed_cost_map[request_id] = request_confirmed_cost_map.get(request_id, 0.0) + float(total_cost or 0.0)
        request_channels_map.setdefault(request_id, []).append(channel_name or "未知渠道")

    unprofitable_requests = []
    failed_task_charge_pending_refund = []
    request_balance_mismatches = []

    request_balance_filters = []
    request_balance_params = {"limit": RECONCILIATION_LIMIT}
    if range_start:
        request_balance_filters.append("created_at >= :range_start")
        request_balance_params["range_start"] = range_start
    if range_end:
        request_balance_filters.append("created_at < :range_end")
        request_balance_params["range_end"] = range_end
    request_balance_window_clause = ""
    if request_balance_filters:
        request_balance_window_clause = " AND ".join(request_balance_filters) + " AND"
    request_balance_rows = (
        await db.execute(
            text(
                f"""
                WITH usage_by_req AS (
                    SELECT
                        request_id,
                        max(model) AS model,
                        max(user_id) AS user_id,
                        max(org_id) AS org_id,
                        round(sum(CASE WHEN charge_source = 'balance' THEN charge ELSE 0 END)::numeric, 6) AS usage_charge,
                        max(created_at) AS created_at
                    FROM usage_logs
                    WHERE {request_balance_window_clause}
                      request_id IS NOT NULL
                      AND request_id <> ''
                    GROUP BY request_id
                ),
                adjustment_by_req AS (
                    SELECT
                        request_id,
                        round(sum(CASE WHEN direction = 'debit' THEN amount ELSE -amount END)::numeric, 6) AS balance_net_debit
                    FROM balance_adjustments
                    WHERE request_id IS NOT NULL
                      AND request_id <> ''
                      AND status = 'applied'
                      AND adjustment_type IN (
                          'pre_consume',
                          'settle_charge',
                          'settle_refund',
                          'refund',
                          'usage_charge'
                      )
                    GROUP BY request_id
                )
                SELECT
                    u.request_id,
                    u.model,
                    u.user_id,
                    u.org_id,
                    u.usage_charge,
                    coalesce(a.balance_net_debit, 0) AS balance_net_debit,
                    round((coalesce(a.balance_net_debit, 0) - u.usage_charge)::numeric, 6) AS diff,
                    u.created_at
                FROM usage_by_req u
                LEFT JOIN adjustment_by_req a ON a.request_id = u.request_id
                WHERE abs(coalesce(a.balance_net_debit, 0) - u.usage_charge) > 0.0001
                ORDER BY abs(coalesce(a.balance_net_debit, 0) - u.usage_charge) DESC
                LIMIT :limit
                """
            ),
            request_balance_params,
        )
    ).all()

    for usage_id, request_id, model, user_id, org_id, charge, usage_cost, status, created_at in usage_rows:
        if not request_id:
            continue

        charge_value = float(charge or 0.0)
        fallback_cost = float(usage_cost or 0.0)
        confirmed_cost = request_confirmed_cost_map.get(request_id, 0.0)
        display_cost = confirmed_cost if confirmed_cost > 0 else fallback_cost
        actor_name = org_map.get(org_id) or user_map.get(user_id) or "未知用户"

        if confirmed_cost > charge_value + 1e-9:
            unprofitable_requests.append({
                "issue_key": f"unprofitable_request:{request_id}",
                "title": "请求渠道成本高于收入",
                "detail": f"请求 {request_id} 的已确认渠道成本高于用户收入",
                "usage_id": usage_id,
                "request_id": request_id,
                "model": model,
                "actor": actor_name,
                "charge": round(charge_value, 6),
                "channel_cost": round(confirmed_cost, 6),
                "cost": round(confirmed_cost, 6),
                "profit": round(charge_value - confirmed_cost, 6),
                "channels": request_channels_map.get(request_id, []),
                "channel": " / ".join(request_channels_map.get(request_id, [])) if request_channels_map.get(request_id) else None,
                "created_at": created_at.isoformat() if created_at else None,
            })

    for request_id, model, user_id, org_id, usage_charge, balance_net_debit, diff, created_at in request_balance_rows:
        actor_name = org_map.get(org_id) or user_map.get(user_id) or "未知用户"
        request_balance_mismatches.append({
            "issue_key": f"request_balance_mismatch:{request_id}",
            "title": "请求用量收费与余额流水不一致",
            "detail": f"请求 {request_id} 的 usage charge 与余额流水净扣款不一致",
            "request_id": request_id,
            "model": model,
            "actor": actor_name,
            "charge": round(float(usage_charge or 0.0), 6),
            "balance_net_debit": round(float(balance_net_debit or 0.0), 6),
            "diff": round(float(diff or 0.0), 6),
            "profit": round(-abs(float(diff or 0.0)), 6),
            "created_at": created_at.isoformat() if created_at else None,
        })

    failed_task_cost_not_reversed = []
    for task_id, request_id, task_type, model_name, status, error_message, created_at, charge, cost, refunded_at, refund_amount, log_id, cost_status, cost_amount, channel_name in task_rows:
        charge_value = round(float(charge or 0.0), 6)
        if status not in {"failed", "cancelled"}:
            continue
        detected_refund = max(
            float(refund_amount or 0.0),
            refund_by_task.get(task_id, 0.0),
            refund_by_request.get(request_id, 0.0) if request_id else 0.0,
        )
        if charge_value > 0 and detected_refund + 1e-9 < charge_value:
            failed_task_charge_pending_refund.append({
                "issue_key": f"failed_task_charge_pending_refund:{task_id}",
                "title": "失败任务已收费且未发现退款",
                "detail": f"任务 {task_id} 已{status}，存在收费记录且未发现足额退款流水",
                "task_id": task_id,
                "request_id": request_id,
                "task_type": task_type,
                "model": model_name,
                "task_status": status,
                "channel": channel_name or "未知渠道",
                "charge": charge_value,
                "cost": round(float(cost or 0.0), 6),
                "refund_amount": round(detected_refund, 6),
                "refunded_at": refunded_at.isoformat() if refunded_at else None,
                "error_message": error_message,
                "created_at": created_at.isoformat() if created_at else None,
            })
        if not log_id:
            continue
        if cost_status == "reversed":
            continue
        failed_task_cost_not_reversed.append({
            "issue_key": f"failed_task_cost_not_reversed:{task_id}",
            "title": "失败任务渠道成本未回退",
            "detail": f"任务 {task_id} 已{status}，但渠道成本流水状态仍为 {cost_status or 'missing'}",
            "task_id": task_id,
            "task_type": task_type,
            "model": model_name,
            "task_status": status,
            "channel": channel_name or "未知渠道",
            "channel_cost_log_id": log_id,
            "channel_cost_status": cost_status or "missing",
            "channel_cost": round(float(cost_amount or 0.0), 6),
            "cost": round(float(cost_amount or 0.0), 6),
            "charge": charge_value,
            "fallback_cost": round(float(cost or 0.0), 6),
            "error_message": error_message,
            "created_at": created_at.isoformat() if created_at else None,
        })

    failed_task_charge_pending_refund.sort(key=lambda row: row["created_at"] or "", reverse=True)
    failed_task_cost_not_reversed.sort(key=lambda row: row["created_at"] or "", reverse=True)
    unprofitable_requests.sort(key=lambda row: row["profit"])
    request_balance_mismatches.sort(key=lambda row: abs(row["diff"]), reverse=True)

    await _sync_reconciliation_issue_pool(
        db, "charged_without_channel_cost", "error", []
    )
    request_balance_mismatches = await _sync_reconciliation_issue_pool(
        db, "request_balance_mismatch", "error", request_balance_mismatches
    )
    failed_task_charge_pending_refund = await _sync_reconciliation_issue_pool(
        db, "failed_task_charge_pending_refund", "error", failed_task_charge_pending_refund
    )
    failed_task_cost_not_reversed = await _sync_reconciliation_issue_pool(
        db, "failed_task_cost_not_reversed", "error", failed_task_cost_not_reversed
    )
    unprofitable_requests = await _sync_reconciliation_issue_pool(
        db, "unprofitable_request", "warning", unprofitable_requests
    )

    summary = {
        "total_issues": len(request_balance_mismatches) + len(failed_task_charge_pending_refund) + len(failed_task_cost_not_reversed) + len(unprofitable_requests),
        "request_balance_mismatch": len(request_balance_mismatches),
        "failed_task_charge_pending_refund": len(failed_task_charge_pending_refund),
        "failed_task_cost_not_reversed": len(failed_task_cost_not_reversed),
        "unprofitable_requests": len(unprofitable_requests),
        "days": day_count,
        "period": period,
    }

    return {
        "summary": summary,
        "request_balance_mismatch": request_balance_mismatches[:RECONCILIATION_LIMIT],
        "failed_task_charge_pending_refund": failed_task_charge_pending_refund[:RECONCILIATION_LIMIT],
        "failed_task_cost_not_reversed": failed_task_cost_not_reversed[:RECONCILIATION_LIMIT],
        "unprofitable_requests": unprofitable_requests[:RECONCILIATION_LIMIT],
    }


@router.get("/reconciliation")
async def reconciliation_analysis(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    return await _run_reconciliation_analysis(db, days, start_date=start_date, end_date=end_date)


@router.put("/reconciliation/issues/{issue_id}/status")
async def update_reconciliation_issue_status(
    issue_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_super_admin),
):
    status = str(data.get("status") or "").strip()
    handling_note = (data.get("handling_note") or "").strip() or None
    if status not in RECONCILIATION_STATUSES:
        raise HTTPException(status_code=400, detail="无效状态")

    result = await db.execute(select(ReconciliationIssue).where(ReconciliationIssue.id == issue_id))
    issue = result.scalar_one_or_none()
    if not issue:
        raise HTTPException(status_code=404, detail="异常记录不存在")

    issue.status = status
    issue.resolved_at = now_shanghai() if status in {"resolved", "ignored"} else None
    issue.handling_note = handling_note
    issue.handled_by = user.username
    issue.handled_at = now_shanghai()
    await db.flush()

    return {
        "message": "状态已更新",
        "issue_id": issue.id,
        "status": issue.status,
        "updated_by": user.username,
        "handling_note": issue.handling_note,
        "handled_at": issue.handled_at.isoformat() if issue.handled_at else None,
    }


# ─── 用量导出 CSV ──────────────────────────────────────────────────────────────

@router.get("/export")
async def export_usage(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    model: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """导出用量日志为 CSV 文件"""
    range_start, range_end, _period, _day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=7,
        max_days=365,
    )
    query = (
        select(UsageLog)
        .order_by(UsageLog.created_at.desc())
        .limit(10000)
    )
    if range_start:
        query = query.where(UsageLog.created_at >= range_start)
    if range_end:
        query = query.where(UsageLog.created_at < range_end)
    query = _apply_permission_filter(query, user)
    if model:
        query = query.where(UsageLog.model == model)

    result = await db.execute(query)
    logs = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "时间", "请求ID", "模型", "上游模型", "类型",
        "输入Token", "输出Token", "总Token",
        "上游成本(¥)", "计费(¥)", "延迟(ms)", "TTFT(ms)", "状态", "流式",
    ])
    for log in logs:
        writer.writerow([
            log.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            log.request_id,
            log.model,
            log.upstream_model,
            log.request_type,
            log.prompt_tokens,
            log.completion_tokens,
            log.total_tokens,
            f"{log.cost:.6f}",
            f"{log.charge:.6f}",
            log.latency_ms,
            log.ttft_ms if log.ttft_ms is not None else "",
            log.status,
            "是" if log.is_stream else "否",
        ])

    output.seek(0)
    filename = f"usage_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),  # BOM for Excel
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ─── 错误分析 ──────────────────────────────────────────────────────────────────


def _classify_error(error_message: str | None, status: str = "error") -> str:
    """将错误消息分类为可读类别，结合 status 字段辅助判断"""
    if status == "timeout":
        return "请求超时"
    if not error_message:
        return "上游异常"  # 有错误状态但无消息，归类为上游异常
    msg = error_message.lower()
    if any(k in msg for k in ["auth", "401", "403", "unauthorized", "forbidden", "api_key", "invalid key"]):
        return "认证错误"
    if any(k in msg for k in ["quota", "billing", "insufficient", "balance", "credit"]):
        return "额度不足"
    if any(k in msg for k in ["rate_limit", "rate limit", "429", "too many request", "throttl"]):
        return "请求限流"
    if any(k in msg for k in ["timeout", "timed out", "504", "deadline"]):
        return "请求超时"
    if any(k in msg for k in ["overloaded", "503", "overload", "capacity", "unavailable"]):
        return "服务过载"
    if any(k in msg for k in ["content_policy", "safety", "content filter", "moderation", "flagged"]):
        return "内容过滤"
    if any(k in msg for k in ["not found", "404", "model_not_found", "does not exist", "no such model"]):
        return "模型未找到"
    if any(k in msg for k in ["500", "502", "internal", "bad gateway", "server error"]):
        return "上游异常"
    if any(k in msg for k in ["connect", "connection", "dns", "network", "refused", "reset"]):
        return "连接失败"
    return "其他错误"


@router.get("/error-analysis")
async def error_analysis(
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    days: int | str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """调用错误分析"""
    if days not in (None, ""):
        since, _period, _day_count = _dashboard_days_window(days, default_days=7, max_days=365)
        if since is None:
            start_date = None
            end_date = None
        else:
            start_date = start_date or since
            end_date = end_date or now_shanghai()
    else:
        if not start_date:
            start_date = now_shanghai() - timedelta(days=7)
        if not end_date:
            end_date = now_shanghai()
    start_date = _strip_tz(start_date)
    end_date = _strip_tz(end_date)

    base_filter = []
    if start_date:
        base_filter.append(UsageLog.created_at >= start_date)
    if end_date:
        base_filter.append(UsageLog.created_at <= end_date)

    # 总请求数
    total_query = select(func.count(UsageLog.id)).where(*base_filter)
    total_query = _apply_permission_filter(total_query, user)
    total_count = (await db.execute(total_query)).scalar() or 0

    # 错误总数
    error_query = select(func.count(UsageLog.id)).where(*base_filter, UsageLog.status.in_(FAILURE_STATUSES))
    error_query = _apply_permission_filter(error_query, user)
    error_total = (await db.execute(error_query)).scalar() or 0

    error_rate = round(error_total / total_count, 4) if total_count > 0 else 0

    # 按模型分组（含最后错误时间）
    error_case = func.sum(case((UsageLog.status.in_(FAILURE_STATUSES), 1), else_=0))
    last_error_at = func.max(case((UsageLog.status.in_(FAILURE_STATUSES), UsageLog.created_at)))
    by_model_query = (
        select(
            UsageLog.model,
            func.count(UsageLog.id).label("total"),
            error_case.label("errors"),
            last_error_at.label("last_error_at"),
        )
        .where(*base_filter)
        .group_by(UsageLog.model)
        .order_by(error_case.desc())
    )
    by_model_query = _apply_permission_filter(by_model_query, user)
    by_model = []
    for r in (await db.execute(by_model_query)).all():
        model_total = int(r[1])
        model_errors = int(r[2] or 0)
        by_model.append({
            "model": r[0],
            "error_count": model_errors,
            "total_count": model_total,
            "rate": round(model_errors / model_total, 4) if model_total > 0 else 0,
            "last_error_at": r[3].isoformat() if r[3] else None,
        })

    # 每个出错模型的 top 错误原因（同时查 status 辅助分类）
    models_with_errors = [m["model"] for m in by_model if m["error_count"] > 0]
    if models_with_errors:
        top_err_q = (
            select(
                UsageLog.model,
                UsageLog.error_message,
                UsageLog.status,
                func.count(UsageLog.id).label("cnt"),
            )
            .where(
                *base_filter,
                UsageLog.status.in_(FAILURE_STATUSES),
                UsageLog.model.in_(models_with_errors),
            )
            .group_by(UsageLog.model, UsageLog.error_message, UsageLog.status)
            .order_by(UsageLog.model, func.count(UsageLog.id).desc())
        )
        top_err_q = _apply_permission_filter(top_err_q, user)
        top_errors: dict[str, tuple[str, str]] = {}  # model -> (error_message, status)
        for r in (await db.execute(top_err_q)).all():
            if r[0] not in top_errors:
                top_errors[r[0]] = (r[1] or "", r[2] or "error")
        for item in by_model:
            raw, st = top_errors.get(item["model"], ("", "error"))
            item["top_error"] = raw
            item["top_error_category"] = _classify_error(raw, st)
    else:
        for item in by_model:
            item["top_error"] = ""
            item["top_error_category"] = ""

    # 按错误分类聚合统计
    by_error_query = (
        select(UsageLog.error_message, UsageLog.status, func.count(UsageLog.id).label("cnt"))
        .where(*base_filter, UsageLog.status.in_(FAILURE_STATUSES))
        .group_by(UsageLog.error_message, UsageLog.status)
        .order_by(func.count(UsageLog.id).desc())
        .limit(10)
    )
    by_error_query = _apply_permission_filter(by_error_query, user)
    # 先按 category 聚合，同一分类的错误合并计数
    cat_counts: dict[str, int] = {}
    for r in (await db.execute(by_error_query)).all():
        cat = _classify_error(r[0], r[1] or "error")
        cat_counts[cat] = cat_counts.get(cat, 0) + int(r[2])
    by_category = sorted(
        [{"category": cat, "count": cnt} for cat, cnt in cat_counts.items()],
        key=lambda x: x["count"], reverse=True,
    )

    task_error_query = select(TaskErrorLog).order_by(TaskErrorLog.created_at.desc()).limit(50)
    if start_date:
        task_error_query = task_error_query.where(TaskErrorLog.created_at >= start_date)
    if end_date:
        task_error_query = task_error_query.where(TaskErrorLog.created_at <= end_date)
    if not is_super_admin(user):
        if is_org_admin(user) and user.org_id:
            task_error_query = task_error_query.where(TaskErrorLog.org_id == user.org_id)
        else:
            task_error_query = task_error_query.where(TaskErrorLog.user_id == user.id)
    task_error_rows = (await db.execute(task_error_query)).scalars().all()
    task_errors = [
        {
            "id": row.id,
            "task_id": row.task_id,
            "request_id": row.request_id,
            "task_type": row.task_type,
            "model_name": row.model_name,
            "stage": row.stage,
            "error_code": row.error_code,
            "error_message": row.error_message,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in task_error_rows
    ]

    return {
        "error_total": error_total,
        "error_rate": error_rate,
        "total_requests": total_count,
        "by_model": by_model,
        "by_category": by_category,
        "task_error_total": len(task_errors),
        "task_errors": task_errors,
    }


# ─── 利润分析（仅 super_admin）───────────────────────────────────────────────

@router.get("/profit")
async def profit_analysis(
    days: int | str | None = Query(None),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """全局利润分析"""
    range_start, range_end, period, day_count = _dashboard_range_window(
        days,
        start_date=start_date,
        end_date=end_date,
        default_days=30,
        max_days=365,
    )
    usage_query = (
        select(
            UsageLog.request_id,
            UsageLog.model,
            UsageLog.org_id,
            Organization.name,
            UsageLog.charge,
            UsageLog.cost,
            UsageLog.total_tokens,
            UsageLog.created_at,
        )
        .outerjoin(Organization, UsageLog.org_id == Organization.id)
        .order_by(UsageLog.created_at.asc())
    )
    if range_start:
        usage_query = usage_query.where(UsageLog.created_at >= range_start)
    if range_end:
        usage_query = usage_query.where(UsageLog.created_at < range_end)
    usage_rows = (await db.execute(usage_query)).all()

    confirmed_cost_query = (
        select(
            ChannelCostLog.request_id,
            ChannelCostLog.channel_id,
            Channel.name,
            ChannelCostLog.cost_amount,
        )
        .join(Channel, ChannelCostLog.channel_id == Channel.id)
        .where(ChannelCostLog.status == "confirmed")
    )
    if range_start:
        confirmed_cost_query = confirmed_cost_query.where(ChannelCostLog.created_at >= range_start)
    if range_end:
        confirmed_cost_query = confirmed_cost_query.where(ChannelCostLog.created_at < range_end)
    confirmed_cost_rows = (await db.execute(confirmed_cost_query)).all()

    request_cost_map: dict[str, float] = {}
    request_channel_costs: dict[str, list[tuple[str, float]]] = {}
    for request_id, _channel_id, channel_name, cost_amount in confirmed_cost_rows:
        if not request_id:
            continue
        cost_value = float(cost_amount or 0.0)
        request_cost_map[request_id] = request_cost_map.get(request_id, 0.0) + cost_value
        request_channel_costs.setdefault(request_id, []).append((channel_name or "未知渠道", cost_value))

    summary = {
        "total_requests": 0,
        "total_cost": 0.0,
        "total_charge": 0.0,
        "total_tokens": 0,
    }
    model_stats: dict[str, dict] = {}
    org_stats: dict[str, dict] = {}
    channel_stats: dict[str, dict] = {}
    trend_stats: dict[str, dict] = {}

    for request_id, model, org_id, org_name, charge, usage_cost, total_tokens, created_at in usage_rows:
        resolved_cost = request_cost_map.get(request_id, float(usage_cost or 0.0))
        charge_value = float(charge or 0.0)
        tokens_value = int(total_tokens or 0)
        day_key = str(created_at.date())
        org_key = org_name or ("未归属组织" if org_id else "个人用户")

        summary["total_requests"] += 1
        summary["total_cost"] += resolved_cost
        summary["total_charge"] += charge_value
        summary["total_tokens"] += tokens_value

        model_bucket = model_stats.setdefault(model, {"model": model, "requests": 0, "cost": 0.0, "charge": 0.0, "tokens": 0})
        model_bucket["requests"] += 1
        model_bucket["cost"] += resolved_cost
        model_bucket["charge"] += charge_value
        model_bucket["tokens"] += tokens_value

        org_bucket = org_stats.setdefault(org_key, {"org": org_key, "requests": 0, "cost": 0.0, "charge": 0.0})
        org_bucket["requests"] += 1
        org_bucket["cost"] += resolved_cost
        org_bucket["charge"] += charge_value

        trend_bucket = trend_stats.setdefault(day_key, {"date": day_key, "cost": 0.0, "charge": 0.0})
        trend_bucket["cost"] += resolved_cost
        trend_bucket["charge"] += charge_value

        allocations = request_channel_costs.get(request_id)
        if allocations:
            allocated_total_cost = sum(item[1] for item in allocations) or 0.0
            for channel_name, channel_cost in allocations:
                channel_bucket = channel_stats.setdefault(channel_name, {"channel": channel_name, "requests": 0, "cost": 0.0, "charge": 0.0})
                channel_bucket["requests"] += 1
                channel_bucket["cost"] += channel_cost
                if allocated_total_cost > 0:
                    channel_bucket["charge"] += charge_value * (channel_cost / allocated_total_cost)
        else:
            channel_bucket = channel_stats.setdefault("未记录渠道成本", {"channel": "未记录渠道成本", "requests": 0, "cost": 0.0, "charge": 0.0})
            channel_bucket["requests"] += 1
            channel_bucket["cost"] += resolved_cost
            channel_bucket["charge"] += charge_value

    if range_start and range_end:
        start_day = range_start.date()
        last_day = (range_end - timedelta(microseconds=1)).date()
        if (last_day - start_day).days + 1 > 365:
            start_day = last_day - timedelta(days=364)
        trend_dates = [start_day + timedelta(days=i) for i in range((last_day - start_day).days + 1)]
    elif day_count is None:
        today = now_shanghai().date()
        usage_dates = [created_at.date() for *_rest, created_at in usage_rows if created_at]
        if usage_dates:
            start_day = max(min(usage_dates), today - timedelta(days=365))
        else:
            start_day = today
        trend_dates = [start_day + timedelta(days=i) for i in range((today - start_day).days + 1)]
    else:
        trend_dates = [(now_shanghai() - timedelta(days=day_count - 1 - i)).date() for i in range(day_count)]

    trend_out = []
    for d in trend_dates:
        key = str(d)
        item = trend_stats.get(key, {"cost": 0.0, "charge": 0.0})
        cost = round(float(item["cost"]), 4)
        charge = round(float(item["charge"]), 4)
        trend_out.append({"date": key, "cost": cost, "charge": charge, "profit": round(charge - cost, 4)})

    total_cost = round(summary["total_cost"], 4)
    total_charge = round(summary["total_charge"], 4)

    by_model_out = []
    for item in sorted(model_stats.values(), key=lambda row: row["charge"], reverse=True):
        charge_value = float(item["charge"])
        cost_value = float(item["cost"])
        by_model_out.append({
            "model": item["model"],
            "requests": int(item["requests"]),
            "cost": round(cost_value, 4),
            "charge": round(charge_value, 4),
            "profit": round(charge_value - cost_value, 4),
            "profit_rate": round((charge_value - cost_value) / charge_value * 100, 1) if charge_value else 0,
            "tokens": int(item["tokens"]),
        })

    by_org_out = []
    for item in sorted(org_stats.values(), key=lambda row: row["charge"], reverse=True)[:20]:
        charge_value = float(item["charge"])
        cost_value = float(item["cost"])
        by_org_out.append({
            "org": item["org"],
            "requests": int(item["requests"]),
            "cost": round(cost_value, 4),
            "charge": round(charge_value, 4),
            "profit": round(charge_value - cost_value, 4),
        })

    by_channel_out = []
    for item in sorted(channel_stats.values(), key=lambda row: row["cost"], reverse=True):
        charge_value = float(item["charge"])
        cost_value = float(item["cost"])
        by_channel_out.append({
            "channel": item["channel"],
            "requests": int(item["requests"]),
            "cost": round(cost_value, 4),
            "charge": round(charge_value, 4),
            "profit": round(charge_value - cost_value, 4),
            "profit_rate": round((charge_value - cost_value) / charge_value * 100, 1) if charge_value else 0,
        })

    return {
        "summary": {
            "total_requests": int(summary["total_requests"]),
            "total_cost": total_cost,
            "total_charge": total_charge,
            "total_profit": round(total_charge - total_cost, 4),
            "profit_rate": round((total_charge - total_cost) / total_charge * 100, 1) if total_charge else 0,
            "total_tokens": int(summary["total_tokens"]),
            "period": period,
        },
        "by_model": by_model_out,
        "by_org": by_org_out,
        "by_channel": by_channel_out,
        "trend": trend_out,
    }


# ─── 模型定价管理（仅 super_admin）──────────────────────────────────────────

@router.get("/model-pricing")
async def list_model_pricing(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取所有渠道下的模型定价"""
    result = await db.execute(
        select(ChannelModel, Channel.name, Channel.provider, Channel.status)
        .join(Channel, ChannelModel.channel_id == Channel.id)
        .order_by(Channel.priority.desc(), ChannelModel.model_name)
    )
    rows = result.all()
    return [
        {
            "id": cm.id, "channel_id": cm.channel_id,
            "channel_name": ch_name, "channel_provider": ch_provider,
            "channel_status": ch_status,
            "model_name": cm.model_name, "upstream_model": cm.upstream_model,
            "input_price": cm.input_price, "output_price": cm.output_price,
            "is_active": cm.is_active,
        }
        for cm, ch_name, ch_provider, ch_status in rows
    ]


@router.put("/model-pricing/{model_id}")
async def update_model_pricing(
    model_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新单个模型的定价"""
    result = await db.execute(select(ChannelModel).where(ChannelModel.id == model_id))
    cm = result.scalar_one_or_none()
    if not cm:
        raise HTTPException(404, "模型不存在")
    if "input_price" in data:
        cm.input_price = float(data["input_price"])
    if "output_price" in data:
        cm.output_price = float(data["output_price"])
    if "is_active" in data:
        cm.is_active = bool(data["is_active"])
    if "model_name" in data:
        cm.model_name = data["model_name"]
    await db.flush()
    return {"message": "更新成功"}


# ─── 告警规则 CRUD（Feature 4）──────────────────────────────────────────────

@router.get("/alert-rules")
async def list_alert_rules(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取所有告警规则"""
    result = await db.execute(
        select(AlertRule)
        .where(AlertRule.metric != "balance")
        .order_by(AlertRule.created_at.desc())
    )
    rules = result.scalars().all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "is_active": r.is_active,
            "metric": r.metric,
            "operator": r.operator,
            "threshold": r.threshold,
            "window_minutes": r.window_minutes,
            "channel_id": r.channel_id,
            "model_name": r.model_name,
            "webhook_url": r.webhook_url,
            "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rules
    ]


@router.post("/alert-rules")
async def create_alert_rule(
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """创建告警规则"""
    valid_metrics = {"error_rate", "latency_avg", "ttft_avg", "request_count"}
    valid_operators = {"gt", "lt", "gte", "lte", "eq"}

    metric = data.get("metric")
    operator = data.get("operator")
    if metric not in valid_metrics:
        raise HTTPException(400, f"无效的监控指标，可选: {', '.join(valid_metrics)}")
    if operator not in valid_operators:
        raise HTTPException(400, f"无效的运算符，可选: {', '.join(valid_operators)}")

    rule = AlertRule(
        id=str(uuid.uuid4()),
        name=data.get("name", ""),
        is_active=data.get("is_active", True),
        metric=metric,
        operator=operator,
        threshold=float(data.get("threshold", 0)),
        window_minutes=int(data.get("window_minutes", 5)),
        channel_id=data.get("channel_id"),
        model_name=data.get("model_name"),
        webhook_url=data.get("webhook_url"),
    )
    db.add(rule)
    await db.flush()
    return {"message": "创建成功", "id": rule.id}


@router.post("/alert-rules/recommended")
async def create_recommended_alert_rules_api(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """幂等生成生产推荐告警规则。"""
    from app.core.default_alert_rules import create_recommended_alert_rules

    result = await create_recommended_alert_rules(db)
    return {"message": "推荐规则已生成", **result}


@router.put("/alert-rules/{rule_id}")
async def update_alert_rule(
    rule_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新告警规则"""
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404, "规则不存在")

    if "metric" in data:
        valid_metrics = {"error_rate", "latency_avg", "ttft_avg", "request_count"}
        if data["metric"] not in valid_metrics:
            raise HTTPException(400, f"无效的监控指标，可选: {', '.join(valid_metrics)}")

    for field in ["name", "is_active", "metric", "operator", "threshold",
                  "window_minutes", "channel_id", "model_name", "webhook_url"]:
        if field in data:
            val = data[field]
            if field == "threshold":
                val = float(val)
            elif field == "window_minutes":
                val = int(val)
            elif field == "is_active":
                val = bool(val)
            setattr(rule, field, val)

    await db.flush()
    return {"message": "更新成功"}


@router.delete("/alert-rules/{rule_id}")
async def delete_alert_rule(
    rule_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """删除告警规则"""
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(404, "规则不存在")
    await db.delete(rule)
    await db.flush()
    return {"message": "删除成功"}


@router.post("/alert-rules/evaluate")
async def evaluate_alert_rules(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """手动触发告警规则评估"""
    from app.core.alert_evaluator import evaluate_all_rules
    triggered = await evaluate_all_rules()
    return {"message": f"评估完成，触发 {triggered} 条告警", "triggered": triggered}
