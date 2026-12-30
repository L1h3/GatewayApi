import uuid

from sqlalchemy import select

from app.core.cache import config_cache
from app.models.config import SystemConfig
from app.models.organization import Organization
from app.models.payment import RechargeRecord
from app.models.user import User


EXPERIENCE_GIFT_AMOUNT = 5.0


async def get_experience_gift_amount(db) -> float:
    cached = config_cache.get("experience_gift_amount")
    if cached is not None:
        try:
            return max(0.0, float(cached))
        except (TypeError, ValueError):
            return EXPERIENCE_GIFT_AMOUNT

    result = await db.execute(
        select(SystemConfig).where(SystemConfig.key == "experience_gift_amount")
    )
    row = result.scalar_one_or_none()
    if row:
        try:
            amount = max(0.0, float(row.value))
            config_cache.set("experience_gift_amount", amount)
            return amount
        except (TypeError, ValueError):
            pass

    config_cache.set("experience_gift_amount", EXPERIENCE_GIFT_AMOUNT)
    return EXPERIENCE_GIFT_AMOUNT


async def grant_user_experience_gift(
    db,
    user: User,
    *,
    operator: str = "system",
    remark: str = "新用户体验金",
) -> float:
    """给独立用户发放体验金。组织成员不发。"""
    if user.org_id:
        return 0.0
    existing = await db.execute(
        select(RechargeRecord.id).where(
            RechargeRecord.user_id == user.id,
            RechargeRecord.type == "gift",
        )
    )
    if existing.first():
        return 0.0
    amount = await get_experience_gift_amount(db)
    if amount <= 0:
        return 0.0

    user.balance = float(user.balance or 0.0) + amount
    record = RechargeRecord(
        id=str(uuid.uuid4()),
        user_id=user.id,
        amount=amount,
        type="gift",
        operator=operator,
        remark=remark,
    )
    db.add(record)
    try:
        from app.core.distribution import add_non_commissionable_credit
        await add_non_commissionable_credit(
            db,
            user_id=user.id,
            amount=amount,
            source_type="experience_gift",
            source_id=record.id,
        )
    except Exception:
        pass
    await db.flush()
    return amount


async def grant_org_experience_gift(
    db,
    org: Organization,
    *,
    operator: str = "system",
    remark: str = "新组织体验金",
) -> float:
    """给新组织发放体验金。组织成员共享组织余额，不再单独发。"""
    existing = await db.execute(
        select(RechargeRecord.id).where(
            RechargeRecord.org_id == org.id,
            RechargeRecord.type == "gift",
        )
    )
    if existing.first():
        return 0.0
    amount = await get_experience_gift_amount(db)
    if amount <= 0:
        return 0.0

    org.balance = float(org.balance or 0.0) + amount
    db.add(
        RechargeRecord(
            id=str(uuid.uuid4()),
            org_id=org.id,
            amount=amount,
            type="gift",
            operator=operator,
            remark=remark,
        )
    )
    await db.flush()
    return amount


async def ensure_user_experience_gift(
    db,
    user: User,
    *,
    operator: str = "system",
    remark: str = "历史漏发体验金补偿",
) -> float:
    """为历史漏发的独立用户做幂等补发。"""
    return await grant_user_experience_gift(db, user, operator=operator, remark=remark)
