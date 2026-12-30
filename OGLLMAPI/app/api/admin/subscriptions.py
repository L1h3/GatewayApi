"""订阅管理 API — 套餐 CRUD、用户订阅管理"""

import uuid
import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import require_super_admin, get_current_user, authenticate_api_key
from app.models.user import User
from app.models.subscription import SubscriptionPlan, UserSubscription, SubscriptionOrder
from app.models.config import AuditLog
from app.config import now_shanghai
from app.core.subscription_service import (
    activate_subscription, get_active_subscription, get_subscription_usage,
    expire_due_subscriptions,
)

router = APIRouter(prefix="/subscriptions", tags=["订阅管理"])


# ---- Schemas ----

class PlanCreate(BaseModel):
    name: str = Field(max_length=100)
    description: str | None = None
    price: float = Field(gt=0)
    original_price: float | None = None
    billing_cycle: str = "monthly"
    cycle_days: int = 30
    quota_tokens: int = 0
    quota_requests: int = 0
    quota_amount: float = 0.0
    user_group: str = "basic"
    allowed_models: list[str] | None = None
    rate_limit: int = 60
    sort_order: int = 0

class PlanUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    price: float | None = None
    original_price: float | None = None
    billing_cycle: str | None = None
    cycle_days: int | None = None
    quota_tokens: int | None = None
    quota_requests: int | None = None
    quota_amount: float | None = None
    user_group: str | None = None
    allowed_models: list[str] | None = None
    rate_limit: int | None = None
    sort_order: int | None = None
    is_active: bool | None = None

class SubscribeRequest(BaseModel):
    plan_id: str
    payment_method: str = "balance"  # balance/alipay
    auto_renew: bool = True
    accepted_billing_terms: bool = False
    legal_versions: dict[str, str] = Field(default_factory=dict)


# ---- 套餐管理(管理员) ----

@router.get("/plans")
async def list_plans(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(
        select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order, SubscriptionPlan.price)
    )
    plans = result.scalars().all()
    return [_plan_to_dict(p) for p in plans]


@router.post("/plans")
async def create_plan(
    data: PlanCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    plan = SubscriptionPlan(id=str(uuid.uuid4()), **data.model_dump())
    db.add(plan)
    await db.flush()
    return _plan_to_dict(plan)


@router.put("/plans/{plan_id}")
async def update_plan(
    plan_id: str,
    data: PlanUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404, "套餐不存在")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(plan, k, v)
    await db.flush()
    return _plan_to_dict(plan)


@router.delete("/plans/{plan_id}")
async def delete_plan(
    plan_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404, "套餐不存在")
    plan.is_active = False
    return {"message": "已停用"}


# ---- 用户订阅管理(管理员) ----

@router.get("/list")
async def list_subscriptions(
    status: str | None = None,
    user_id: str | None = None,
    page: int = 1,
    size: int = 20,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    query = select(UserSubscription).order_by(UserSubscription.created_at.desc())
    if status:
        query = query.where(UserSubscription.status == status)
    if user_id:
        query = query.where(UserSubscription.user_id == user_id)
    query = query.offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    subs = result.scalars().all()

    # 批量查询 username 和 plan_name
    user_ids = list({s.user_id for s in subs})
    plan_ids = list({s.plan_id for s in subs})
    user_map = {}
    plan_map = {}
    if user_ids:
        uq = await db.execute(select(User.id, User.username).where(User.id.in_(user_ids)))
        user_map = {row[0]: row[1] for row in uq}
    if plan_ids:
        pq = await db.execute(select(SubscriptionPlan.id, SubscriptionPlan.name).where(SubscriptionPlan.id.in_(plan_ids)))
        plan_map = {row[0]: row[1] for row in pq}

    rows = []
    for s in subs:
        d = _sub_to_dict(s)
        d["username"] = user_map.get(s.user_id)
        d["plan_name"] = plan_map.get(s.plan_id)
        rows.append(d)
    return rows


@router.post("/grant")
async def grant_subscription(
    user_id: str,
    plan_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """管理员直接为用户开通订阅"""
    plan_result = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id))
    plan = plan_result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404, "套餐不存在")

    sub = await activate_subscription(db, user_id, plan)
    return _sub_to_dict(sub)


@router.post("/expire-due")
async def trigger_expire(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """手动触发到期订阅处理"""
    count = await expire_due_subscriptions(db)
    return {"expired": count}


# ---- 用户自助(通过 JWT) ----

@router.get("/my")
async def my_subscription(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取我的当前订阅"""
    sub = await get_active_subscription(db, user.id)
    if not sub:
        return {"subscription": None}

    plan_result = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id))
    plan = plan_result.scalar_one_or_none()
    if not plan:
        return {"subscription": None}

    usage = await get_subscription_usage(sub, plan)
    return {"subscription": usage}


@router.get("/plans/available")
async def available_plans(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """获取可购买的套餐列表"""
    result = await db.execute(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.is_active == True)
        .order_by(SubscriptionPlan.sort_order, SubscriptionPlan.price)
    )
    return [_plan_to_dict(p) for p in result.scalars().all()]


@router.post("/subscribe")
async def subscribe(
    data: SubscribeRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """用户订阅套餐"""
    if not data.accepted_billing_terms:
        raise HTTPException(status_code=400, detail="请先阅读并同意充值与退款规则")

    plan_result = await db.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.id == data.plan_id, SubscriptionPlan.is_active == True)
    )
    plan = plan_result.scalar_one_or_none()
    if not plan:
        raise HTTPException(404, "套餐不存在或已停用")

    # 检查余额(balance 支付)
    if data.payment_method == "balance":
        effective_balance = user.balance
        if user.org_id:
            from app.models.organization import Organization
            org_result = await db.execute(select(Organization).where(Organization.id == user.org_id))
            org = org_result.scalar_one_or_none()
            if org:
                effective_balance = org.balance

        if effective_balance < plan.price:
            raise HTTPException(400, f"余额不足，需要 ¥{plan.price}，当前 ¥{effective_balance:.2f}")

        # 扣款
        from sqlalchemy import update as sa_update
        if user.org_id:
            from app.models.organization import Organization
            await db.execute(
                sa_update(Organization).where(Organization.id == user.org_id)
                .values(balance=Organization.balance - plan.price)
            )
        else:
            await db.execute(
                sa_update(User).where(User.id == user.id)
                .values(balance=User.balance - plan.price)
            )

    if data.payment_method not in ("balance", "alipay"):
        raise HTTPException(status_code=400, detail="仅支持余额或支付宝支付")

    order_no = f"SUB-{now_shanghai().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8]}"

    # 创建订单
    order = SubscriptionOrder(
        id=str(uuid.uuid4()),
        order_no=order_no,
        user_id=user.id,
        plan_id=plan.id,
        amount=plan.price,
        order_type="new",
        status="paid" if data.payment_method == "balance" else "pending",
        payment_method=data.payment_method,
        paid_at=now_shanghai() if data.payment_method == "balance" else None,
    )
    db.add(order)
    db.add(AuditLog(
        user_id=user.id,
        username=user.username,
        action="billing_terms_consent",
        target_type="subscription_order",
        target_id=order.id,
        target_name=order.order_no,
        detail=json.dumps({
            "accepted_billing_terms": bool(data.accepted_billing_terms),
            "legal_versions": data.legal_versions or {},
            "source": "subscription",
            "payment_method": data.payment_method,
            "auto_renew": bool(data.auto_renew),
        }, ensure_ascii=False),
    ))

    # 激活订阅（余额支付立即激活）
    if data.payment_method == "balance":
        sub = await activate_subscription(db, user.id, plan, org_id=user.org_id)
        sub.auto_renew = data.auto_renew
        order.subscription_id = sub.id
        from app.core.distribution import create_subscription_revenue_event
        await create_subscription_revenue_event(db, order, deduct_non_commissionable=True)
        return {"message": "订阅成功", "subscription_id": sub.id, "order_no": order.order_no}

    # 非余额支付：创建 Payment 记录并调起支付网关
    from app.api.payment import _create_alipay_page_pay
    from app.models.payment import Payment

    try:
        if data.payment_method == "alipay":
            pay_url = await _create_alipay_page_pay(order_no, plan.price)
            pay_type = "redirect"
        else:
            raise HTTPException(status_code=400, detail="不支持的支付方式")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建支付订单失败: {e}")

    payment = Payment(
        id=str(uuid.uuid4()),
        order_no=order_no,
        user_id=user.id,
        org_id=user.org_id,
        amount=plan.price,
        payment_method=data.payment_method,
        status="pending",
        qr_code_url=pay_url,
    )
    db.add(payment)
    await db.flush()

    return {
        "message": "订单已创建，请完成支付",
        "order_no": order_no,
        "pay_url": pay_url,
        "pay_type": pay_type,
    }


# ---- Helpers ----

def _plan_to_dict(p: SubscriptionPlan) -> dict:
    return {
        "id": p.id, "name": p.name, "description": p.description,
        "price": p.price, "original_price": p.original_price,
        "billing_cycle": p.billing_cycle, "cycle_days": p.cycle_days,
        "quota_tokens": p.quota_tokens, "quota_requests": p.quota_requests,
        "quota_amount": p.quota_amount, "user_group": p.user_group,
        "allowed_models": p.allowed_models, "rate_limit": p.rate_limit,
        "sort_order": p.sort_order, "is_active": p.is_active,
    }

def _sub_to_dict(s: UserSubscription) -> dict:
    return {
        "id": s.id, "user_id": s.user_id, "plan_id": s.plan_id,
        "status": s.status, "auto_renew": s.auto_renew,
        "period_start": s.current_period_start.isoformat() if s.current_period_start else None,
        "period_end": s.current_period_end.isoformat() if s.current_period_end else None,
        "used_tokens": s.used_tokens, "used_requests": s.used_requests,
        "used_amount": s.used_amount, "created_at": s.created_at.isoformat(),
    }
