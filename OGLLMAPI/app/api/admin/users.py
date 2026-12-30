import uuid
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, func, case, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.auth import (
    require_org_admin, get_current_user, hash_password,
    is_super_admin, is_org_admin, can_access_org,
)
from app.core.onboarding_gift import grant_user_experience_gift
from app.core.distribution_access import VALID_DISTRIBUTION_ROLE_CODES
from app.core.register_verification import normalize_email
from app.config import now_shanghai
from app.models.distribution import DistributionUserRole
from app.models.user import User
from app.models.api_key import ApiKey
from app.models.usage import UsageLog
from app.schemas.schemas import (
    UserCreate, UserUpdate, UserResponse,
    ApiKeyCreate, ApiKeyResponse, ApiKeySettingsUpdate,
)
from app.core.usage_status import FAILURE_STATUSES

router = APIRouter(prefix="/users", tags=["用户管理"])


def _normalize_required_email(email: str | None) -> str:
    normalized = normalize_email(email or "")
    if not normalized:
        raise HTTPException(status_code=400, detail="邮箱不能为空")
    return normalized


def _find_user_by_email_stmt(email: str):
    return select(User).where(func.lower(func.trim(User.email)) == normalize_email(email))


def _user_deleted_key_invalid(user_row: tuple | None) -> bool:
    if not user_row:
        return False
    _, _, group, is_active = user_row
    return group == "deleted" or not is_active


def _normalize_distribution_role(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    if value not in VALID_DISTRIBUTION_ROLE_CODES:
        raise HTTPException(status_code=400, detail="不支持的分销身份")
    return value


async def _create_default_api_key_for_user(db: AsyncSession, target: User) -> ApiKey:
    from app.core.billing import get_default_rpm, get_default_quota

    key = ApiKey(
        id=str(uuid.uuid4()),
        name=f"{target.username} 的密钥",
        user_id=target.id,
        org_id=target.org_id,
        rate_limit=await get_default_rpm(),
        quota=await get_default_quota(),
    )
    db.add(key)
    await db.flush()
    return key


async def _sync_distribution_role_rows(db: AsyncSession, user: User) -> None:
    role = _normalize_distribution_role(getattr(user, "distribution_role", None))
    if not role:
        await db.execute(delete(DistributionUserRole).where(DistributionUserRole.user_id == user.id))
        return
    await db.execute(
        delete(DistributionUserRole).where(
            DistributionUserRole.user_id == user.id,
            DistributionUserRole.role_code != role,
        )
    )


async def _key_usage_amounts(db: AsyncSession, key_ids: list[str]) -> dict[str, float]:
    """从 UsageLog 汇总 API Key 的实际消费额。"""
    if not key_ids:
        return {}

    result = await db.execute(
        select(
            UsageLog.api_key_id,
            func.coalesce(func.sum(UsageLog.charge), 0.0),
        )
        .where(UsageLog.api_key_id.in_(key_ids))
        .group_by(UsageLog.api_key_id)
    )
    return {row[0]: round(float(row[1] or 0.0), 4) for row in result.all()}


KEY_BILLING_UNITS = (
    ("token", "按 Token"),
    ("request", "按次"),
    ("second", "按秒"),
)


def _normalize_key_billing_unit(unit: str | None) -> str:
    return unit if unit in {"request", "second"} else "token"


def _format_key_billing_breakdown(rows) -> list[dict]:
    buckets = {
        unit: {
            "unit": unit,
            "label": label,
            "records": 0,
            "tokens": 0,
            "billed_requests": 0,
            "billed_seconds": 0,
            "charge": 0.0,
            "share": 0.0,
        }
        for unit, label in KEY_BILLING_UNITS
    }

    for row in rows:
        unit = _normalize_key_billing_unit(row[0])
        bucket = buckets[unit]
        bucket["records"] += int(row[1] or 0)
        bucket["tokens"] += int(row[2] or 0)
        bucket["billed_requests"] += int(row[3] or 0)
        bucket["billed_seconds"] += int(row[4] or 0)
        bucket["charge"] += float(row[5] or 0)

    total_charge = sum(item["charge"] for item in buckets.values())
    for unit, _label in KEY_BILLING_UNITS:
        item = buckets[unit]
        raw_charge = float(item["charge"])
        item["charge"] = round(raw_charge, 4)
        item["share"] = round(max(0.0, min(100.0, raw_charge / total_charge * 100)), 1) if total_charge > 0 else 0.0

    return [buckets[unit] for unit, _label in KEY_BILLING_UNITS]


async def _key_billing_breakdown(
    db: AsyncSession,
    key_id: str,
    *,
    since: datetime | None = None,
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
        )
        .where(UsageLog.api_key_id == key_id)
        .group_by(UsageLog.billing_unit)
    )
    if since:
        query = query.where(UsageLog.created_at >= since)

    rows = (await db.execute(query)).all()
    return _format_key_billing_breakdown(rows)


async def _user_usage_stats(db: AsyncSession, user_ids: list[str]) -> dict[str, dict]:
    """按用户汇总累计和本月用量，用于组织成员列表。"""
    if not user_ids:
        return {}

    now = now_shanghai()
    month_start = datetime(now.year, now.month, 1)
    stats = {
        user_id: {
            "usage_total_requests": 0,
            "usage_total_tokens": 0,
            "usage_total_charge": 0.0,
            "usage_month_requests": 0,
            "usage_month_tokens": 0,
            "usage_month_charge": 0.0,
        }
        for user_id in user_ids
    }

    total_result = await db.execute(
        select(
            UsageLog.user_id,
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.charge), 0.0),
        )
        .where(UsageLog.user_id.in_(user_ids))
        .group_by(UsageLog.user_id)
    )
    for user_id, requests, tokens, charge in total_result.all():
        bucket = stats.setdefault(user_id, {})
        bucket["usage_total_requests"] = int(requests or 0)
        bucket["usage_total_tokens"] = int(tokens or 0)
        bucket["usage_total_charge"] = round(float(charge or 0.0), 4)

    month_result = await db.execute(
        select(
            UsageLog.user_id,
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.charge), 0.0),
        )
        .where(
            UsageLog.user_id.in_(user_ids),
            UsageLog.created_at >= month_start,
        )
        .group_by(UsageLog.user_id)
    )
    for user_id, requests, tokens, charge in month_result.all():
        bucket = stats.setdefault(user_id, {})
        bucket["usage_month_requests"] = int(requests or 0)
        bucket["usage_month_tokens"] = int(tokens or 0)
        bucket["usage_month_charge"] = round(float(charge or 0.0), 4)

    return stats


@router.get("", response_model=list[UserResponse])
async def list_users(
    org_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_org_admin),
):
    """super_admin看全部(可按组织筛选)，org_admin只看本组织"""
    query = (
        select(User)
        .where(User.group != "deleted")
        .options(selectinload(User.organization))
        .order_by(User.created_at.desc())
    )

    if is_super_admin(user):
        if org_id:
            query = query.where(User.org_id == org_id)
    elif is_org_admin(user):
        # org_admin 只能看到本组织的用户，且不能看到 super_admin
        if user.org_id is None:
            # 没有分配组织的 org_admin 只能看到自己
            query = query.where(User.id == user.id)
        else:
            query = query.where(
                User.org_id == user.org_id,
                User.role != "super_admin",
            )

    result = await db.execute(query)
    users = result.scalars().all()
    user_ids = [u.id for u in users]
    users_with_active_key = set()
    if user_ids:
        key_result = await db.execute(
            select(ApiKey.user_id).where(ApiKey.user_id.in_(user_ids), ApiKey.is_active == True)
        )
        users_with_active_key = {row[0] for row in key_result.all()}
    usage_stats = await _user_usage_stats(db, user_ids)
    return [
        UserResponse(
            id=u.id, username=u.username, email=u.email, role=u.role,
            distribution_role=u.distribution_role,
            org_id=u.org_id, org_name=u.organization.name if u.organization else None,
            balance=u.balance,
            org_balance=u.organization.balance if u.organization else None,
            has_active_key=u.id in users_with_active_key,
            **usage_stats.get(u.id, {}),
            is_active=u.is_active, created_at=u.created_at,
        )
        for u in users
    ]


@router.post("", response_model=UserResponse)
async def create_user(
    data: UserCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_org_admin),
):
    """super_admin可创建任意用户，org_admin只能在本组织内创建"""
    existing = await db.execute(select(User).where(User.username == data.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="用户名已存在")

    email = _normalize_required_email(data.email)
    dup_email = await db.execute(_find_user_by_email_stmt(email))
    if dup_email.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="邮箱已被使用")

    # 权限检查
    if not is_super_admin(user):
        if data.role != "user":
            raise HTTPException(status_code=403, detail="组织管理员只能创建普通用户，管理员角色请联系超级管理员设置")
        if data.distribution_role:
            raise HTTPException(status_code=403, detail="无权设置分销身份")
        if data.org_id and data.org_id != user.org_id:
            raise HTTPException(status_code=403, detail="只能在本组织内创建用户")
        if not data.org_id:
            data.org_id = user.org_id  # org_admin创建的用户默认归属本组织

    distribution_role = _normalize_distribution_role(data.distribution_role) if is_super_admin(user) else None
    new_user = User(
        id=str(uuid.uuid4()),
        username=data.username,
        email=email,
        hashed_password=hash_password(data.password),
        role=data.role,
        distribution_role=distribution_role,
        org_id=data.org_id,
    )
    db.add(new_user)
    await db.flush()
    gifted_amount = await grant_user_experience_gift(
        db,
        new_user,
        operator=user.username,
        remark="后台创建独立用户体验金",
    )
    created_key = await _create_default_api_key_for_user(db, new_user) if data.create_api_key else None

    resp = UserResponse(
        id=new_user.id, username=new_user.username, email=new_user.email,
        role=new_user.role, distribution_role=new_user.distribution_role,
        org_id=new_user.org_id, balance=new_user.balance,
        is_active=new_user.is_active, has_active_key=bool(created_key), created_at=new_user.created_at,
    )
    await db.commit()
    payload = resp.model_dump()
    payload["gifted_amount"] = gifted_amount
    if created_key:
        payload["created_api_key"] = created_key.key
        payload["created_api_key_name"] = created_key.name
    return payload


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    """编辑用户信息（邮箱/密码/角色/组织/状态）"""
    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.organization))
    )
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 权限检查
    if not is_super_admin(current):
        if target.org_id != current.org_id:
            raise HTTPException(status_code=403, detail="只能管理本组织的用户")
        if target.role != "user":
            raise HTTPException(status_code=403, detail="组织管理员只能管理本组织普通用户")
        if target.role == "super_admin":
            raise HTTPException(status_code=403, detail="无权操作超级管理员")
        if target.role not in {"user", "org_admin"}:
            raise HTTPException(status_code=403, detail="组织管理员只能管理本组织用户")
        if data.role is not None and data.role != target.role:
            raise HTTPException(status_code=403, detail="组织管理员不能修改系统角色")
        if "distribution_role" in data.model_fields_set and data.distribution_role:
            raise HTTPException(status_code=403, detail="无权设置分销身份")
        if data.org_id and data.org_id != current.org_id:
            raise HTTPException(status_code=403, detail="只能将用户归属到本组织")

    if "email" in data.model_fields_set:
        email = _normalize_required_email(data.email)
        dup_email = await db.execute(
            _find_user_by_email_stmt(email).where(User.id != target.id)
        )
        if dup_email.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="邮箱已被使用")
        target.email = email
    if data.password is not None:
        target.hashed_password = hash_password(data.password)
    if data.role is not None:
        target.role = data.role
    if is_super_admin(current) and "distribution_role" in data.model_fields_set:
        target.distribution_role = _normalize_distribution_role(data.distribution_role)
        await _sync_distribution_role_rows(db, target)
    if data.org_id is not None:
        target.org_id = data.org_id if data.org_id else None
    if data.is_active is not None:
        target.is_active = data.is_active

    await db.flush()
    active_key_count = await db.scalar(
        select(func.count(ApiKey.id)).where(ApiKey.user_id == target.id, ApiKey.is_active == True)
    ) or 0
    return UserResponse(
        id=target.id, username=target.username, email=target.email, role=target.role,
        distribution_role=target.distribution_role,
        org_id=target.org_id, org_name=target.organization.name if target.organization else None,
        balance=target.balance,
        org_balance=target.organization.balance if target.organization else None,
        has_active_key=active_key_count > 0,
        is_active=target.is_active, created_at=target.created_at,
    )


@router.delete("/{user_id}")
async def delete_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    result = await db.execute(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.api_keys))
    )
    target = result.scalar_one_or_none()
    if not target or target.group == "deleted":
        raise HTTPException(status_code=404, detail="用户不存在")

    if target.id == current.id and is_super_admin(current):
        raise HTTPException(status_code=400, detail="不能删除当前登录用户")

    if is_super_admin(current):
        if target.role == "super_admin":
            raise HTTPException(status_code=403, detail="不能删除超级管理员，请改为停用或由更高权限处理")
    else:
        if target.org_id != current.org_id:
            raise HTTPException(status_code=403, detail="只能删除本组织用户")
        if target.role == "super_admin":
            raise HTTPException(status_code=403, detail="无权操作超级管理员")
        if target.role not in {"user", "org_admin"}:
            raise HTTPException(status_code=403, detail="组织管理员只能删除本组织用户")

    usage_count = await db.scalar(
        select(func.count(UsageLog.id)).where(UsageLog.user_id == target.id)
    ) or 0
    from app.models.task import AsyncTask
    task_count = await db.scalar(
        select(func.count(AsyncTask.id)).where(AsyncTask.user_id == target.id)
    ) or 0
    from app.models.subscription import UserSubscription, SubscriptionOrder
    subscription_count = await db.scalar(
        select(func.count(UserSubscription.id)).where(UserSubscription.user_id == target.id)
    ) or 0
    order_count = await db.scalar(
        select(func.count(SubscriptionOrder.id)).where(SubscriptionOrder.user_id == target.id)
    ) or 0
    from app.models.payment import Payment, RechargeRecord
    payment_count = await db.scalar(
        select(func.count(Payment.id)).where(Payment.user_id == target.id)
    ) or 0
    callback_count = await db.scalar(
        select(func.count(RechargeRecord.id)).where(RechargeRecord.user_id == target.id)
    ) or 0
    from app.models.channel_cost import ChannelCostLog
    channel_cost_count = await db.scalar(
        select(func.count(ChannelCostLog.id)).where(ChannelCostLog.user_id == target.id)
    ) or 0
    from app.models.balance_adjustment import BalanceAdjustment
    adjustment_count = await db.scalar(
        select(func.count(BalanceAdjustment.id)).where(BalanceAdjustment.user_id == target.id)
    ) or 0
    from app.models.task_error_log import TaskErrorLog
    task_error_count = await db.scalar(
        select(func.count(TaskErrorLog.id)).where(TaskErrorLog.user_id == target.id)
    ) or 0

    for key in target.api_keys:
        key.is_active = False

    target.username = f"deleted_{target.id[:8]}_{int(time.time())}"
    target.email = f"deleted-{target.id}@local.invalid"
    target.is_active = False
    target.group = "deleted"
    target.session_nonce = str(uuid.uuid4())
    await db.flush()
    return {
        "message": "用户已删除，名下 API Key 已失效",
        "mode": "soft_deleted",
        "history_summary": {
            "usage_count": usage_count,
            "task_count": task_count,
            "subscription_count": subscription_count,
            "order_count": order_count,
            "payment_count": payment_count,
            "recharge_count": callback_count,
            "channel_cost_count": channel_cost_count,
            "adjustment_count": adjustment_count,
            "task_error_count": task_error_count,
        },
    }


@router.put("/{user_id}/toggle")
async def toggle_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")

    # 权限检查
    if not is_super_admin(current):
        if target.org_id != current.org_id:
            raise HTTPException(status_code=403, detail="只能管理本组织的用户")
        if target.role == "super_admin":
            raise HTTPException(status_code=403, detail="无权操作超级管理员")
        if target.role not in {"user", "org_admin"}:
            raise HTTPException(status_code=403, detail="组织管理员只能启停本组织用户")

    target.is_active = not target.is_active
    await db.flush()
    return {"message": f"用户已{'启用' if target.is_active else '禁用'}"}


@router.post("/{user_id}/keys", response_model=ApiKeyResponse)
async def create_key_for_user(
    user_id: str,
    data: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    """管理员为指定用户创建 API 密钥，仅此次返回明文"""
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target.group == "deleted" or not target.is_active:
        raise HTTPException(status_code=400, detail="该用户已删除或已停用，不能创建密钥")

    if not is_super_admin(current):
        if target.org_id != current.org_id:
            raise HTTPException(status_code=403, detail="只能为本组织用户创建密钥")

    from app.core.billing import get_default_rpm, get_default_quota
    rpm = data.rate_limit if data.rate_limit is not None else await get_default_rpm()
    quota = data.quota if data.quota is not None else await get_default_quota()
    key = ApiKey(
        id=str(uuid.uuid4()),
        name=data.name or f"{target.username} 的密钥",
        user_id=target.id,
        org_id=target.org_id,
        rate_limit=rpm,
        quota=quota,
    )
    db.add(key)
    await db.flush()

    resp = ApiKeyResponse.model_validate(key)
    resp.username = target.username
    return resp


# ============ 一键同步 API Key ============

@router.post("/keys/sync-org")
async def sync_org_keys(
    org_id: str | None = None,
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    """为组织内所有没有活跃密钥的用户各自创建一个密钥。
    - org_admin: 只能同步本组织
    - super_admin: 可指定 org_id，不传则同步全部有 org 的用户
    """
    import secrets as _secrets

    # 权限 & org 范围
    if is_super_admin(current):
        target_org_id = org_id  # None = 全部有 org 的用户
    else:
        target_org_id = current.org_id

    # 查询目标用户
    query = select(User).where(User.is_active == True, User.role != "super_admin")
    if target_org_id:
        query = query.where(User.org_id == target_org_id)
    else:
        query = query.where(User.org_id != None)

    result = await db.execute(query)
    users_in_org = result.scalars().all()

    # 查出这些用户已有的活跃密钥
    user_ids = [u.id for u in users_in_org]
    existing_result = await db.execute(
        select(ApiKey.user_id).where(ApiKey.user_id.in_(user_ids), ApiKey.is_active == True)
    )
    users_with_key = {row[0] for row in existing_result.all()}

    created = []
    skipped = []
    from app.core.billing import get_default_rpm, get_default_quota
    rpm = await get_default_rpm()
    quota = await get_default_quota()
    for u in users_in_org:
        if u.id in users_with_key:
            skipped.append({"username": u.username, "reason": "已有活跃密钥"})
            continue

        raw_key = "sk-og-" + _secrets.token_urlsafe(32)
        key = ApiKey(
            id=str(uuid.uuid4()),
            name=f"{u.username} 的密钥",
            key=raw_key,
            user_id=u.id,
            org_id=u.org_id,
            rate_limit=rpm,
            quota=quota,
        )
        db.add(key)
        created.append({"username": u.username, "key": raw_key})

    await db.flush()
    return {"created": created, "skipped": skipped}


# ============ API Key 管理 ============

@router.get("/keys", response_model=list[ApiKeyResponse])
async def list_keys(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """super_admin看全部，org_admin看本组织，user看自己"""
    query = select(ApiKey).order_by(ApiKey.created_at.desc())

    if is_super_admin(user):
        pass
    elif is_org_admin(user):
        query = query.where(ApiKey.org_id == user.org_id)
    else:
        query = query.where(ApiKey.user_id == user.id)

    result = await db.execute(query)
    keys = result.scalars().all()
    usage_amounts = await _key_usage_amounts(db, [k.id for k in keys])

    # 为管理员视图补充 username
    user_ids = list({k.user_id for k in keys})
    user_map: dict[str, tuple[str, str | None, str, bool]] = {}
    if user_ids:
        uq = await db.execute(select(User.id, User.username, User.group, User.is_active).where(User.id.in_(user_ids)))
        user_map = {row[0]: row for row in uq}

    out = []
    for k in keys:
        r = ApiKeyResponse.model_validate(k)
        r.used_amount = usage_amounts.get(k.id, 0.0)
        owner_row = user_map.get(k.user_id)
        r.username = owner_row[1] if owner_row else None
        if _user_deleted_key_invalid(owner_row):
            r.invalid_reason = "user_deleted"
            r.is_active = False
        out.append(r)
    return out


@router.post("/keys", response_model=ApiKeyResponse)
async def create_key(
    data: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 组织普通成员不能自行创建密钥，只能由管理员分发
    if user.group == "deleted" or not user.is_active:
        raise HTTPException(403, "当前用户已失效，不能创建密钥")
    if user.org_id and user.role == "user":
        raise HTTPException(403, "组织成员的密钥由管理员分发，请联系组织管理员")
    from app.core.billing import get_default_rpm, get_default_quota
    if is_super_admin(user) or is_org_admin(user):
        rpm = data.rate_limit if data.rate_limit is not None else await get_default_rpm()
        quota = data.quota if data.quota is not None else await get_default_quota()
    else:
        rpm = await get_default_rpm()
        quota = await get_default_quota()
    key = ApiKey(
        id=str(uuid.uuid4()),
        name=data.name,
        user_id=user.id,
        org_id=user.org_id,
        allowed_models=data.allowed_models if data.allowed_models else None,
        allowed_ips=data.allowed_ips if data.allowed_ips else None,
        rate_limit=rpm,
        quota=quota,
        expires_at=data.expires_at,
    )
    db.add(key)
    await db.flush()
    return key


@router.post("/keys/batch")
async def batch_key_action(
    data: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """批量操作 API 密钥: enable/disable/delete"""
    action = data.get("action")
    key_ids = data.get("key_ids", [])

    if action not in ("enable", "disable", "delete"):
        raise HTTPException(status_code=400, detail="无效操作，支持: enable, disable, delete")
    if not key_ids:
        raise HTTPException(status_code=400, detail="请选择至少一个密钥")

    result = await db.execute(select(ApiKey).where(ApiKey.id.in_(key_ids)))
    keys = result.scalars().all()

    found_ids = {k.id for k in keys}
    success = 0
    failed = 0
    errors = []

    for key in keys:
        # 权限检查
        if is_super_admin(user):
            pass
        elif is_org_admin(user) and key.org_id == user.org_id:
            pass
        elif key.user_id == user.id:
            pass
        else:
            errors.append({"id": key.id, "name": key.name, "error": "无权操作此Key"})
            failed += 1
            continue

        try:
            owner_row = await db.execute(
                select(User.id, User.username, User.group, User.is_active).where(User.id == key.user_id)
            )
            owner = owner_row.first()
            if action == "enable":
                if _user_deleted_key_invalid(owner):
                    errors.append({"id": key.id, "name": key.name, "error": "该密钥归属用户已删除，无法重新启用"})
                    failed += 1
                    continue
                key.is_active = True
                success += 1
            elif action == "disable":
                key.is_active = False
                success += 1
            elif action == "delete":
                usage_count = await db.scalar(
                    select(func.count(UsageLog.id)).where(UsageLog.api_key_id == key.id)
                ) or 0
                from app.models.task import AsyncTask
                task_count = await db.scalar(
                    select(func.count(AsyncTask.id)).where(AsyncTask.api_key_id == key.id)
                ) or 0
                if usage_count > 0 or task_count > 0 or key.last_used_at or (key.used_amount or 0) > 0:
                    errors.append({"id": key.id, "name": key.name, "error": "该密钥已有历史调用记录，无法彻底删除，请改用禁用"})
                    failed += 1
                    continue
                await db.delete(key)
                success += 1
        except Exception as e:
            errors.append({"id": key.id, "name": key.name, "error": str(e)})
            failed += 1

    for kid in key_ids:
        if kid not in found_ids:
            errors.append({"id": kid, "name": "未知", "error": "密钥不存在"})
            failed += 1

    await db.flush()
    return {"success": success, "failed": failed, "errors": errors}


@router.put("/keys/{key_id}/name")
async def rename_key(
    key_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """重命名 API 密钥"""
    result = await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API Key不存在")

    if is_super_admin(user):
        pass
    elif is_org_admin(user) and key.org_id == user.org_id:
        pass
    elif key.user_id == user.id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权操作此Key")

    name = (data.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="名称不能为空")
    key.name = name
    await db.flush()
    return {"message": "已更新", "name": key.name}


@router.put("/keys/{key_id}/settings")
async def update_key_settings(
    key_id: str,
    data: ApiKeySettingsUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新 API 密钥的请求频率和单 Key 消费限额。"""
    result = await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API Key不存在")

    if is_super_admin(user):
        pass
    elif is_org_admin(user) and key.org_id == user.org_id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权修改此 Key 设置，请联系管理员")

    if data.rate_limit is None and data.quota is None:
        raise HTTPException(status_code=400, detail="请至少修改一个设置")
    if data.rate_limit is not None:
        key.rate_limit = data.rate_limit
    if data.quota is not None:
        key.quota = data.quota
    await db.flush()
    return {
        "message": "已更新",
        "rate_limit": key.rate_limit,
        "quota": key.quota,
    }


@router.put("/keys/{key_id}/charge-mode")
async def update_key_charge_mode(
    key_id: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新 API 密钥的计费模式 (auto/balance/free)"""
    result = await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API Key不存在")

    # 计费模式只允许管理员修改，普通用户无权设置（防止绕过扣费）
    if is_super_admin(user):
        pass
    elif is_org_admin(user) and key.org_id == user.org_id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权修改计费模式，请联系管理员")

    mode = data.get("charge_mode", "auto")
    if mode not in ("auto", "balance", "free"):
        raise HTTPException(status_code=400, detail="无效的计费模式，可选: auto/balance/free")
    key.charge_mode = mode
    await db.flush()
    return {"message": "已更新", "charge_mode": key.charge_mode}


@router.delete("/keys/{key_id}")
async def delete_key(
    key_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API Key不存在")

    # 权限检查
    if is_super_admin(user):
        pass
    elif is_org_admin(user) and key.org_id == user.org_id:
        pass
    elif key.user_id == user.id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权操作此Key")
    usage_count = await db.scalar(
        select(func.count(UsageLog.id)).where(UsageLog.api_key_id == key.id)
    ) or 0
    from app.models.task import AsyncTask
    task_count = await db.scalar(
        select(func.count(AsyncTask.id)).where(AsyncTask.api_key_id == key.id)
    ) or 0

    if usage_count > 0 or task_count > 0 or key.last_used_at or (key.used_amount or 0) > 0:
        raise HTTPException(status_code=400, detail="该密钥已有历史调用记录，无法彻底删除，请改用禁用")

    await db.delete(key)
    await db.flush()
    return {"message": "已删除"}


# ============ API Key 独立统计 ============

@router.get("/keys/{key_id}/stats")
async def get_key_stats(
    key_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取单个 API Key 的统计数据。
    - 普通用户只能查自己的 Key
    - org_admin 可查组织内的 Key
    - super_admin 可查全部
    """
    # 查询 Key 并做权限校验
    result = await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API Key不存在")

    if is_super_admin(user):
        pass
    elif is_org_admin(user) and key.org_id == user.org_id:
        pass
    elif key.user_id == user.id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权查看此Key的统计")

    now = now_shanghai()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    async def _aggregate(since: datetime | None = None):
        q = select(
            func.count(UsageLog.id),
            func.coalesce(func.sum(UsageLog.total_tokens), 0),
            func.coalesce(func.sum(UsageLog.charge), 0),
            func.coalesce(func.sum(case((UsageLog.status == "success", 1), else_=0)), 0),
            func.coalesce(func.sum(case((UsageLog.status.in_(FAILURE_STATUSES), 1), else_=0)), 0),
            func.coalesce(func.sum(case((UsageLog.status == "running", 1), else_=0)), 0),
            func.coalesce(func.avg(case((UsageLog.status == "success", UsageLog.latency_ms), else_=None)), 0),
        ).where(UsageLog.api_key_id == key_id)
        if since:
            q = q.where(UsageLog.created_at >= since)
        r = await db.execute(q)
        row = r.one()
        requests = int(row[0] or 0)
        success_requests = int(row[3] or 0)
        return {
            "requests": requests,
            "tokens": int(row[1] or 0),
            "cost": round(float(row[2] or 0), 4),
            "success_requests": success_requests,
            "failed_requests": int(row[4] or 0),
            "running_requests": int(row[5] or 0),
            "success_rate": round(success_requests / requests * 100, 1) if requests else 0.0,
            "avg_latency_ms": int(round(float(row[6] or 0))),
        }

    total, today, month = await _aggregate(), await _aggregate(today_start), await _aggregate(month_start)
    billing_breakdown = await _key_billing_breakdown(db, key_id)
    month_billing_breakdown = await _key_billing_breakdown(db, key_id, since=month_start)
    today_billing_breakdown = await _key_billing_breakdown(db, key_id, since=today_start)
    used_amount = total["cost"]

    return {
        "total_requests": total["requests"],
        "total_tokens": total["tokens"],
        "total_cost": total["cost"],
        "total_success_requests": total["success_requests"],
        "total_failed_requests": total["failed_requests"],
        "total_running_requests": total["running_requests"],
        "total_success_rate": total["success_rate"],
        "total_avg_latency_ms": total["avg_latency_ms"],
        "today_requests": today["requests"],
        "today_tokens": today["tokens"],
        "today_cost": today["cost"],
        "today_success_requests": today["success_requests"],
        "today_failed_requests": today["failed_requests"],
        "today_running_requests": today["running_requests"],
        "today_success_rate": today["success_rate"],
        "today_avg_latency_ms": today["avg_latency_ms"],
        "month_requests": month["requests"],
        "month_tokens": month["tokens"],
        "month_cost": month["cost"],
        "month_success_requests": month["success_requests"],
        "month_failed_requests": month["failed_requests"],
        "month_running_requests": month["running_requests"],
        "month_success_rate": month["success_rate"],
        "month_avg_latency_ms": month["avg_latency_ms"],
        "billing_breakdown": billing_breakdown,
        "month_billing_breakdown": month_billing_breakdown,
        "today_billing_breakdown": today_billing_breakdown,
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "quota": key.quota,
        "used_amount": used_amount,
    }
