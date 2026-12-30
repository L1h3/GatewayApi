import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy import update as sa_update

from app.config import now_shanghai
from app.database import get_db
from app.core.auth import require_super_admin, require_org_admin, get_current_user, is_super_admin, hash_password
from app.core.onboarding_gift import grant_org_experience_gift
from app.core.register_verification import normalize_email
from app.models.api_key import ApiKey
from app.models.usage import UsageLog
from app.models.user import User
from app.models.organization import Organization
from app.models.payment import RechargeRecord
from app.models.config import AuditLog
from app.schemas.schemas import OrgCreate, OrgUpdate, OrgResponse

router = APIRouter(prefix="/organizations", tags=["组织管理"])


async def _org_metrics(
    db: AsyncSession, org_ids: list[str]
) -> tuple[dict[str, int], dict[str, int], dict[str, float]]:
    """批量统计组织下的用户数、API Key 数和本月消耗，避免逐个组织查询。"""
    if not org_ids:
        return {}, {}, {}
    user_rows = await db.execute(
        select(User.org_id, func.count(User.id))
        .where(User.org_id.in_(org_ids))
        .group_by(User.org_id)
    )
    key_rows = await db.execute(
        select(ApiKey.org_id, func.count(ApiKey.id))
        .where(ApiKey.org_id.in_(org_ids))
        .group_by(ApiKey.org_id)
    )
    now = now_shanghai()
    month_start = datetime(now.year, now.month, 1)
    usage_rows = await db.execute(
        select(UsageLog.org_id, func.coalesce(func.sum(UsageLog.charge), 0.0))
        .where(UsageLog.org_id.in_(org_ids), UsageLog.created_at >= month_start)
        .group_by(UsageLog.org_id)
    )
    return (
        {org_id: int(count) for org_id, count in user_rows},
        {org_id: int(count) for org_id, count in key_rows},
        {org_id: float(amount) for org_id, amount in usage_rows},
    )


@router.get("", response_model=list[OrgResponse])
async def list_organizations(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_org_admin),
):
    """super_admin看全部，org_admin只看自己的组织，普通用户禁止访问"""
    if is_super_admin(user):
        result = await db.execute(select(Organization).order_by(Organization.created_at.desc()))
        orgs = list(result.scalars().all())
    elif user.org_id:
        result = await db.execute(select(Organization).where(Organization.id == user.org_id))
        org = result.scalar_one_or_none()
        orgs = [org] if org else []
    else:
        orgs = []

    user_counts, key_counts, month_usage = await _org_metrics(db, [org.id for org in orgs])
    return [
        OrgResponse.model_validate(org).model_copy(update={
            "user_count": user_counts.get(org.id, 0),
            "key_count": key_counts.get(org.id, 0),
            "month_usage": round(month_usage.get(org.id, 0.0), 2),
        })
        for org in orgs
    ]


@router.post("")
async def create_organization(
    data: OrgCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    existing = await db.execute(select(Organization).where(Organization.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="组织名称已存在")

    # 检查管理员用户名是否冲突
    admin_username = data.admin_username
    admin_email = normalize_email(data.admin_email) if data.admin_email else None
    admin_password = data.admin_password
    if admin_username:
        dup = await db.execute(select(User).where(User.username == admin_username))
        if dup.scalar_one_or_none():
            raise HTTPException(status_code=400, detail=f"用户名「{admin_username}」已存在")
        dup_email = await db.execute(
            select(User).where(func.lower(func.trim(User.email)) == admin_email)
        )
        if dup_email.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="管理员邮箱已被使用")

    org_data = data.model_dump(exclude={"admin_username", "admin_email", "admin_password"})
    org = Organization(id=str(uuid.uuid4()), **org_data)
    db.add(org)
    await db.flush()
    gifted_amount = await grant_org_experience_gift(
        db,
        org,
        operator=admin.username,
        remark="新组织体验金",
    )
    org_detail = f"创建组织「{org.name}」"
    org_detail += f"，赠送体验金 ¥{gifted_amount:.2f}"
    if admin_username:
        org_detail += f", 同时创建管理员账号「{admin_username}」"
    db.add(AuditLog(user_id=admin.id, username=admin.username, action="create_org",
                    target_type="org", target_id=org.id, target_name=org.name,
                    detail=org_detail,
                    ip=request.client.host if request.client else None))

    created_admin = None
    if admin_username and admin_password:
        created_admin = User(
            id=str(uuid.uuid4()),
            username=admin_username,
            email=admin_email,
            hashed_password=hash_password(admin_password),
            role="org_admin",
            org_id=org.id,
        )
        db.add(created_admin)

    await db.flush()
    await db.commit()
    await db.refresh(org)
    from app.schemas.schemas import OrgResponse
    return {
        "org": OrgResponse.model_validate(org).model_dump(),
        "gifted_amount": gifted_amount,
        "admin_created": created_admin is not None,
        "admin_username": admin_username if created_admin else None,
    }


@router.put("/{org_id}", response_model=OrgResponse)
async def update_organization(
    org_id: str,
    data: OrgUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="组织不存在")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(org, field, value)

    await db.flush()
    return org


@router.delete("/{org_id}")
async def delete_organization(
    org_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="组织不存在")
    db.add(AuditLog(user_id=admin.id, username=admin.username, action="delete_org",
                    target_type="org", target_id=org_id, target_name=org.name,
                    detail=f"删除组织「{org.name}」及其关联数据",
                    ip=request.client.host if request.client else None))
    # 先将关联数据 org_id 置空，避免 FK 约束冲突
    from sqlalchemy import update as sa_update
    from app.models.user import User as UserModel
    from app.models.payment import RechargeRecord
    from app.models.api_key import ApiKey as ApiKeyModel
    await db.execute(sa_update(UserModel).where(UserModel.org_id == org_id).values(org_id=None))
    await db.execute(sa_update(RechargeRecord).where(RechargeRecord.org_id == org_id).values(org_id=None))
    await db.execute(sa_update(ApiKeyModel).where(ApiKeyModel.org_id == org_id).values(org_id=None))
    await db.delete(org)
    return {"message": "删除成功"}


@router.post("/{org_id}/recharge")
async def recharge_organization(
    org_id: str,
    amount: float,
    request: Request,
    remark: str | None = None,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    result = await db.execute(select(Organization).where(Organization.id == org_id))
    org = result.scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="组织不存在")

    await db.execute(
        sa_update(Organization).where(Organization.id == org_id)
        .values(balance=Organization.balance + amount)
    )
    await db.refresh(org)

    record = RechargeRecord(
        id=str(uuid.uuid4()),
        org_id=org_id,
        amount=amount,
        type="manual",
        operator=admin.username,
        remark=remark,
    )
    db.add(record)
    db.add(AuditLog(user_id=admin.id, username=admin.username, action="recharge_org",
                    target_type="org", target_id=org_id, target_name=org.name,
                    detail=f"充值 ¥{amount}，备注: {remark or ''}",
                    ip=request.client.host if request.client else None))
    await db.flush()

    return {"message": f"充值成功，当前余额: {org.balance:.2f}"}
