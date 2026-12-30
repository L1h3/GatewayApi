"""组织模型可见性策略管理（org_admin / super_admin）"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import get_current_user, is_org_admin, is_super_admin, require_org_admin
from app.database import get_db
from app.models.organization import Organization
from app.models.published_model import PublishedModel
from app.models.user import User

router = APIRouter(tags=["组织模型权限"])


def _normalize_model_ids(values) -> list[str]:
    if not isinstance(values, list):
        return []
    seen: dict[str, None] = {}
    for value in values:
        if isinstance(value, str) and value.strip():
            seen[value.strip()] = None
    return list(seen.keys())


class OrgPolicyUpdate(BaseModel):
    mode: str = "all"
    allowed_model_ids: list[str] = []

    @field_validator("mode")
    @classmethod
    def check_mode(cls, v: str) -> str:
        v = (v or "all").strip().lower()
        if v not in ("all", "custom"):
            raise ValueError("mode 只支持 all 或 custom")
        return v


class MemberExtraUpdate(BaseModel):
    model_ids: list[str] = []


async def _resolve_target_org(db: AsyncSession, current: User, org_id: str | None) -> Organization:
    """org_admin 固定本组织；super_admin 需显式 org_id"""
    if is_super_admin(current):
        if not org_id:
            raise HTTPException(status_code=422, detail="请指定 org_id")
        org = await db.get(Organization, org_id)
        if not org:
            raise HTTPException(status_code=404, detail="组织不存在")
        return org
    if is_org_admin(current) and current.org_id:
        if org_id and org_id != current.org_id:
            raise HTTPException(status_code=403, detail="只能管理本组织的模型权限")
        org = await db.get(Organization, current.org_id)
        if not org:
            raise HTTPException(status_code=404, detail="组织不存在")
        return org
    raise HTTPException(status_code=403, detail="仅组织管理员可管理模型权限")


@router.get("/model-policy")
async def get_model_policy(
    org_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    """组织模型权限总览：策略 + 全部已发布模型 + 成员附加白名单"""
    org = await _resolve_target_org(db, current, org_id)
    policy = org.model_policy if isinstance(org.model_policy, dict) else {"mode": "all", "allowed_model_ids": []}

    published = (await db.execute(
        select(PublishedModel)
        .where(PublishedModel.is_published == True)
        .order_by(PublishedModel.model_id)
    )).scalars().all()
    all_models = [
        {
            "model_id": pm.model_id,
            "display_name": pm.display_name or pm.model_id,
            "category": pm.category or "chat",
            "input_price": pm.effective_sale_input or pm.input_price or 0.0,
            "output_price": pm.effective_sale_output or pm.output_price or 0.0,
        }
        for pm in published
    ]

    members = (await db.execute(
        select(User)
        .where(User.org_id == org.id, User.is_active == True)
        .order_by(User.username)
    )).scalars().all()
    member_rows = [
        {
            "user_id": m.id,
            "username": m.username,
            "role": m.role,
            "model_allow_extra": m.model_allow_extra if isinstance(m.model_allow_extra, list) else [],
        }
        for m in members
    ]

    return {
        "org_id": org.id,
        "org_name": org.name,
        "mode": policy.get("mode") or "all",
        "allowed_model_ids": _normalize_model_ids(policy.get("allowed_model_ids")),
        "all_models": all_models,
        "members": member_rows,
    }


@router.put("/model-policy")
async def update_model_policy(
    data: OrgPolicyUpdate,
    org_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    """更新组织基线策略（mode=all 时忽略 allowed_model_ids）"""
    org = await _resolve_target_org(db, current, org_id)
    allowed = _normalize_model_ids(data.allowed_model_ids) if data.mode == "custom" else []
    if data.mode == "custom":
        published_ids = set((await db.execute(
            select(PublishedModel.model_id).where(PublishedModel.is_published == True)
        )).scalars().all())
        unknown = [mid for mid in allowed if mid not in published_ids]
        if unknown:
            raise HTTPException(status_code=422, detail=f"以下模型不存在或未发布: {', '.join(unknown[:5])}")
    org.model_policy = {"mode": data.mode, "allowed_model_ids": allowed}
    await db.commit()
    return {"org_id": org.id, "mode": data.mode, "allowed_model_ids": allowed}


@router.put("/model-policy/member/{user_id}")
async def update_member_model_extra(
    user_id: str,
    data: MemberExtraUpdate,
    org_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current: User = Depends(require_org_admin),
):
    """更新成员附加白名单（仅对自定义模式的组织有意义；管理员角色不受限）。
    基线内已全员可见的模型会被自动剔除，不作为"额外"存储"""
    org = await _resolve_target_org(db, current, org_id)
    result = await db.execute(select(User).where(User.id == user_id))
    member = result.scalar_one_or_none()
    if not member or member.org_id != org.id:
        raise HTTPException(status_code=404, detail="成员不存在或不属于该组织")
    extra = _normalize_model_ids(data.model_ids)
    policy = org.model_policy if isinstance(org.model_policy, dict) else {}
    if (str(policy.get("mode") or "all").strip().lower() or "all") == "custom":
        baseline = {str(v) for v in policy.get("allowed_model_ids") or []}
        extra = [mid for mid in extra if mid not in baseline]
    member.model_allow_extra = extra
    await db.commit()
    return {"user_id": member.id, "username": member.username, "model_allow_extra": member.model_allow_extra}
