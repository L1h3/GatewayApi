"""订阅服务 — 额度预扣、退还、到期处理、自动续期"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription import SubscriptionPlan, UserSubscription
from app.config import now_shanghai

logger = logging.getLogger(__name__)


def _cycle_days(plan: SubscriptionPlan) -> int:
    """获取计划周期天数"""
    cycle_map = {"daily": 1, "weekly": 7, "monthly": 30, "quarterly": 90, "yearly": 365}
    return cycle_map.get(plan.billing_cycle, plan.cycle_days or 30)


async def get_active_subscription(db: AsyncSession, user_id: str) -> UserSubscription | None:
    """获取用户当前有效订阅"""
    result = await db.execute(
        select(UserSubscription)
        .where(
            UserSubscription.user_id == user_id,
            UserSubscription.status == "active",
            UserSubscription.current_period_end >= now_shanghai(),
        )
        .order_by(UserSubscription.current_period_end.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def pre_consume_subscription(
    db: AsyncSession,
    subscription: UserSubscription,
    plan: SubscriptionPlan,
    tokens: int = 0,
    requests: int = 1,
    amount: float = 0.0,
) -> bool:
    """预扣订阅额度（使用 SELECT FOR UPDATE 保证并发安全）

    Returns:
        True = 额度充足, False = 额度不足
    """
    # 加行锁后重新读取最新状态
    result = await db.execute(
        select(UserSubscription)
        .where(UserSubscription.id == subscription.id)
        .with_for_update()
    )
    locked_sub = result.scalar_one_or_none()
    if not locked_sub or locked_sub.status != "active":
        return False

    # 检查 token 额度
    if plan.quota_tokens > 0 and locked_sub.used_tokens + tokens > plan.quota_tokens:
        return False
    # 检查请求次数额度
    if plan.quota_requests > 0 and locked_sub.used_requests + requests > plan.quota_requests:
        return False
    # 检查金额额度
    if plan.quota_amount > 0 and locked_sub.used_amount + amount > plan.quota_amount:
        return False

    # 原子预扣
    locked_sub.used_tokens += tokens
    locked_sub.used_requests += requests
    locked_sub.used_amount += amount
    await db.flush()
    return True


async def refund_subscription(
    db: AsyncSession,
    subscription_id: str,
    tokens: int = 0,
    requests: int = 1,
    amount: float = 0.0,
):
    """退还预扣额度(请求失败时)"""
    await db.execute(
        sa_update(UserSubscription)
        .where(UserSubscription.id == subscription_id)
        .values(
            used_tokens=UserSubscription.used_tokens - tokens,
            used_requests=UserSubscription.used_requests - requests,
            used_amount=UserSubscription.used_amount - amount,
        )
    )
    await db.flush()


async def activate_subscription(
    db: AsyncSession,
    user_id: str,
    plan: SubscriptionPlan,
    payment_id: str | None = None,
    org_id: str | None = None,
) -> UserSubscription:
    """激活新订阅"""
    import uuid
    from app.models.user import User

    now = now_shanghai()
    days = _cycle_days(plan)
    resolved_org_id = org_id
    if resolved_org_id is None:
        user_result = await db.execute(select(User).where(User.id == user_id))
        user = user_result.scalar_one_or_none()
        resolved_org_id = user.org_id if user else None

    sub = UserSubscription(
        id=str(uuid.uuid4()),
        user_id=user_id,
        org_id=resolved_org_id,
        plan_id=plan.id,
        status="active",
        current_period_start=now,
        current_period_end=now + timedelta(days=days),
        payment_id=payment_id,
    )
    db.add(sub)

    # 升级用户组
    await db.execute(
        sa_update(User).where(User.id == user_id).values(
            role=User.role  # 保持 role 不变，通过 group 控制权限
        )
    )

    await db.flush()
    logger.info(f"Subscription activated: user={user_id}, plan={plan.name}, expires={sub.current_period_end}")
    return sub


async def expire_due_subscriptions(db: AsyncSession) -> int:
    """过期到期订阅（使用行锁防止并发冲突）"""
    now = now_shanghai()
    result = await db.execute(
        select(UserSubscription).where(
            UserSubscription.status == "active",
            UserSubscription.current_period_end < now,
        )
    )
    expired_ids = [sub.id for sub in result.scalars().all()]
    count = 0

    for sub_id in expired_ids:
        # 逐行加锁处理，防止与并发 API 请求冲突
        locked_result = await db.execute(
            select(UserSubscription)
            .where(UserSubscription.id == sub_id)
            .with_for_update()
        )
        sub = locked_result.scalar_one_or_none()
        if not sub or sub.status != "active":
            continue

        if sub.auto_renew:
            plan_result = await db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)
            )
            plan = plan_result.scalar_one_or_none()
            if plan and plan.is_active:
                # 尝试扣款（余额不足则不续费）
                renewed = await _charge_for_renewal(db, sub, plan)
                if renewed:
                    days = _cycle_days(plan)
                    sub.current_period_start = now
                    sub.current_period_end = now + timedelta(days=days)
                    sub.used_tokens = 0
                    sub.used_requests = 0
                    sub.used_amount = 0.0
                    logger.info(f"Subscription auto-renewed: {sub.id}")
                    continue
                else:
                    logger.info(f"Subscription auto-renew skipped (insufficient balance): {sub.id}")

        sub.status = "expired"
        count += 1
        logger.info(f"Subscription expired: {sub.id}")

    await db.flush()
    return count


async def _charge_for_renewal(
    db: AsyncSession,
    sub: UserSubscription,
    plan: SubscriptionPlan,
) -> bool:
    """续费时从用户/组织余额扣款。返回 True 表示扣款成功。"""
    from sqlalchemy import update as sa_update
    from app.models.user import User
    from app.models.organization import Organization

    price = plan.price
    if price <= 0:
        return True  # 免费套餐直接续费

    # 优先从组织余额扣
    if sub.org_id:
        result = await db.execute(
            select(Organization).where(Organization.id == sub.org_id).with_for_update()
        )
        org = result.scalar_one_or_none()
        if org and org.balance >= price:
            org.balance -= price
            await db.flush()
            return True
        return False

    # 从用户余额扣
    result = await db.execute(
        select(User).where(User.id == sub.user_id).with_for_update()
    )
    user = result.scalar_one_or_none()
    if user and user.balance >= price:
        user.balance -= price
        await db.flush()
        return True
    return False


async def reset_subscription_quotas(db: AsyncSession) -> int:
    """重置到期周期的额度(针对自动续期的订阅，使用行锁)"""
    now = now_shanghai()
    result = await db.execute(
        select(UserSubscription.id).where(
            UserSubscription.status == "active",
            UserSubscription.current_period_end < now,
            UserSubscription.auto_renew == True,
        )
    )
    sub_ids = [row[0] for row in result.all()]
    count = 0

    for sub_id in sub_ids:
        locked_result = await db.execute(
            select(UserSubscription)
            .where(UserSubscription.id == sub_id)
            .with_for_update()
        )
        sub = locked_result.scalar_one_or_none()
        if not sub or sub.status != "active":
            continue

        plan_result = await db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)
        )
        plan = plan_result.scalar_one_or_none()
        if not plan:
            continue

        days = _cycle_days(plan)
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=days)
        sub.used_tokens = 0
        sub.used_requests = 0
        sub.used_amount = 0.0
        count += 1

    await db.flush()
    return count


async def get_subscription_usage(sub: UserSubscription, plan: SubscriptionPlan) -> dict:
    """获取订阅使用情况"""
    return {
        "plan_name": plan.name,
        "status": sub.status,
        "period_start": sub.current_period_start.isoformat(),
        "period_end": sub.current_period_end.isoformat(),
        "tokens": {"used": sub.used_tokens, "limit": plan.quota_tokens, "remaining": max(0, plan.quota_tokens - sub.used_tokens) if plan.quota_tokens > 0 else -1},
        "requests": {"used": sub.used_requests, "limit": plan.quota_requests, "remaining": max(0, plan.quota_requests - sub.used_requests) if plan.quota_requests > 0 else -1},
        "amount": {"used": round(sub.used_amount, 4), "limit": plan.quota_amount, "remaining": round(max(0, plan.quota_amount - sub.used_amount), 4) if plan.quota_amount > 0 else -1},
        "auto_renew": sub.auto_renew,
    }
