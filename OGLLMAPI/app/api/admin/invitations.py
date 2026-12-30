import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.config import now_shanghai, serialize_shanghai_datetime
from app.core.auth import get_request_client_ip, require_super_admin
from app.core.invitations import can_user_own_invite_code, release_due_invite_rewards, revoke_invite_reward
from app.database import get_db
from app.models.config import AuditLog
from app.models.invitation import UserInviteCode, UserInviteRelation, UserInviteReward
from app.models.user import User


router = APIRouter(prefix="/invitations", tags=["邀请管理"])


class RevokeRewardRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


def _dt(value):
    return serialize_shanghai_datetime(value) if value else None


def _audit(db: AsyncSession, *, admin: User, request: Request, action: str, target_type: str, target_id: str, detail: dict):
    db.add(AuditLog(
        user_id=admin.id,
        username=admin.username,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=json.dumps(detail, ensure_ascii=False),
        ip=get_request_client_ip(request),
    ))


def _eligible_inviter_condition(user_model):
    return user_model.role == "user"


@router.get("/overview")
async def get_invitation_overview(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    await release_due_invite_rewards(db)
    total_codes = await db.scalar(
        select(func.count(UserInviteCode.id))
        .join(User, User.id == UserInviteCode.user_id)
        .where(_eligible_inviter_condition(User))
    )
    active_codes = await db.scalar(
        select(func.count(UserInviteCode.id))
        .join(User, User.id == UserInviteCode.user_id)
        .where(_eligible_inviter_condition(User), UserInviteCode.status == "active")
    )
    inviter = aliased(User)
    total_relations = await db.scalar(
        select(func.count(UserInviteRelation.id))
        .join(inviter, inviter.id == UserInviteRelation.inviter_user_id)
        .where(_eligible_inviter_condition(inviter))
    )
    reward_amount = await db.scalar(
        select(func.coalesce(func.sum(UserInviteReward.amount_snapshot), 0.0))
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
        .where(_eligible_inviter_condition(inviter), UserInviteReward.status == "applied")
    )
    applied_rewards = await db.scalar(
        select(func.count(UserInviteReward.id))
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
        .where(_eligible_inviter_condition(inviter), UserInviteReward.status == "applied")
    )
    revoked_rewards = await db.scalar(
        select(func.count(UserInviteReward.id))
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
        .where(_eligible_inviter_condition(inviter), UserInviteReward.status == "revoked")
    )
    blocked_rewards = await db.scalar(
        select(func.count(UserInviteReward.id))
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
            .where(_eligible_inviter_condition(inviter), UserInviteReward.status == "blocked")
    )
    pending_rewards = await db.scalar(
        select(func.count(UserInviteReward.id))
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
        .where(_eligible_inviter_condition(inviter), UserInviteReward.status == "pending")
    )
    high_risk_relations = await db.scalar(
        select(func.count(UserInviteRelation.id))
        .join(inviter, inviter.id == UserInviteRelation.inviter_user_id)
        .where(_eligible_inviter_condition(inviter), UserInviteRelation.risk_level == "high")
    )
    suspicious_relations = await db.scalar(
        select(func.count(UserInviteRelation.id))
        .join(inviter, inviter.id == UserInviteRelation.inviter_user_id)
        .where(_eligible_inviter_condition(inviter), UserInviteRelation.risk_level == "suspicious")
    )
    return {
        "total_codes": int(total_codes or 0),
        "active_codes": int(active_codes or 0),
        "total_relations": int(total_relations or 0),
        "applied_rewards": int(applied_rewards or 0),
        "reward_amount": float(reward_amount or 0.0),
        "revoked_rewards": int(revoked_rewards or 0),
        "blocked_rewards": int(blocked_rewards or 0),
        "pending_rewards": int(pending_rewards or 0),
        "high_risk_relations": int(high_risk_relations or 0),
        "suspicious_relations": int(suspicious_relations or 0),
    }


@router.get("/codes")
async def list_invite_codes(
    q: str | None = Query(None),
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    conditions = [_eligible_inviter_condition(User)]
    if status:
        conditions.append(UserInviteCode.status == status)
    if q:
        keyword = f"%{q.strip()}%"
        conditions.append(or_(
            UserInviteCode.invite_code.ilike(keyword),
            User.username.ilike(keyword),
            User.email.ilike(keyword),
        ))
    base = select(UserInviteCode).join(User, User.id == UserInviteCode.user_id)
    if conditions:
        base = base.where(*conditions)
    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    result = await db.execute(
        select(UserInviteCode, User)
        .join(User, User.id == UserInviteCode.user_id)
        .where(*conditions)
        .order_by(UserInviteCode.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for code, owner in result.all():
        invited_count = await db.scalar(
            select(func.count(UserInviteRelation.id)).where(UserInviteRelation.invite_code_id == code.id)
        )
        items.append({
            "id": code.id,
            "invite_code": code.invite_code,
            "status": code.status,
            "owner_user_id": owner.id,
            "owner_username": owner.username,
            "owner_email": owner.email,
            "owner_active": owner.is_active,
            "invited_count": int(invited_count or 0),
            "created_at": _dt(code.created_at),
            "last_used_at": _dt(code.last_used_at),
        })
    return {"total": int(total or 0), "items": items}


@router.get("/relations")
async def list_invite_relations(
    q: str | None = Query(None),
    status: str | None = Query(None),
    risk_level: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    await release_due_invite_rewards(db)
    inviter = aliased(User)
    invitee = aliased(User)
    conditions = [_eligible_inviter_condition(inviter)]
    if status:
        conditions.append(UserInviteRelation.status == status)
    if risk_level:
        conditions.append(UserInviteRelation.risk_level == risk_level)
    if q:
        keyword = f"%{q.strip()}%"
        conditions.append(or_(
            inviter.username.ilike(keyword),
            inviter.email.ilike(keyword),
            invitee.username.ilike(keyword),
            invitee.email.ilike(keyword),
            UserInviteRelation.invite_code_snapshot.ilike(keyword),
        ))
    base = (
        select(UserInviteRelation.id)
        .join(inviter, inviter.id == UserInviteRelation.inviter_user_id)
        .join(invitee, invitee.id == UserInviteRelation.invitee_user_id)
    )
    if conditions:
        base = base.where(*conditions)
    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    result = await db.execute(
        select(UserInviteRelation, inviter, invitee)
        .join(inviter, inviter.id == UserInviteRelation.inviter_user_id)
        .join(invitee, invitee.id == UserInviteRelation.invitee_user_id)
        .where(*conditions)
        .order_by(UserInviteRelation.registered_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for relation, inviter_user, invitee_user in result.all():
        items.append({
            "id": relation.id,
            "inviter_user_id": inviter_user.id,
            "inviter_username": inviter_user.username,
            "invitee_user_id": invitee_user.id,
            "invitee_username": invitee_user.username,
            "invitee_email": invitee_user.email,
            "invite_code": relation.invite_code_snapshot,
            "status": relation.status,
            "registered_at": _dt(relation.registered_at),
            "client_ip": relation.client_ip,
            "device_fingerprint_suffix": relation.device_fingerprint_hash[-6:] if relation.device_fingerprint_hash else None,
            "email_domain": relation.email_domain,
            "risk_level": relation.risk_level or "normal",
            "risk_score": int(relation.risk_score or 0),
            "risk_reasons": relation.risk_reasons,
        })
    return {"total": int(total or 0), "items": items}


@router.get("/rewards")
async def list_invite_rewards(
    q: str | None = Query(None),
    status: str | None = Query(None),
    risk_level: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    await release_due_invite_rewards(db)
    inviter = aliased(User)
    invitee = aliased(User)
    conditions = [_eligible_inviter_condition(inviter)]
    if status:
        conditions.append(UserInviteReward.status == status)
    if risk_level:
        conditions.append(UserInviteRelation.risk_level == risk_level)
    if q:
        keyword = f"%{q.strip()}%"
        conditions.append(or_(
            inviter.username.ilike(keyword),
            inviter.email.ilike(keyword),
            invitee.username.ilike(keyword),
            invitee.email.ilike(keyword),
        ))
    base = (
        select(UserInviteReward.id)
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
        .join(invitee, invitee.id == UserInviteReward.invitee_user_id)
        .join(UserInviteRelation, UserInviteRelation.id == UserInviteReward.relation_id)
    )
    if conditions:
        base = base.where(*conditions)
    total = await db.scalar(select(func.count()).select_from(base.subquery()))
    result = await db.execute(
        select(UserInviteReward, inviter, invitee, UserInviteRelation)
        .join(inviter, inviter.id == UserInviteReward.inviter_user_id)
        .join(invitee, invitee.id == UserInviteReward.invitee_user_id)
        .join(UserInviteRelation, UserInviteRelation.id == UserInviteReward.relation_id)
        .where(*conditions)
        .order_by(UserInviteReward.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for reward, inviter_user, invitee_user, relation in result.all():
        items.append({
            "id": reward.id,
            "relation_id": reward.relation_id,
            "inviter_user_id": inviter_user.id,
            "inviter_username": inviter_user.username,
            "invitee_user_id": invitee_user.id,
            "invitee_username": invitee_user.username,
            "amount": float(reward.amount_snapshot or 0.0),
            "status": reward.status,
            "trigger_type": reward.trigger_type,
            "balance_adjustment_id": reward.balance_adjustment_id,
            "revoke_adjustment_id": reward.revoke_adjustment_id,
            "applied_at": _dt(reward.applied_at),
            "available_at": _dt(reward.available_at),
            "release_condition": reward.release_condition,
            "blocked_reason": reward.blocked_reason,
            "revoked_at": _dt(reward.revoked_at),
            "revoke_reason": reward.revoke_reason,
            "risk_level": relation.risk_level or "normal",
            "risk_score": int(relation.risk_score or 0),
            "risk_reasons": relation.risk_reasons,
            "client_ip": relation.client_ip,
            "device_fingerprint_suffix": relation.device_fingerprint_hash[-6:] if relation.device_fingerprint_hash else None,
            "email_domain": relation.email_domain,
            "created_at": _dt(reward.created_at),
        })
    return {"total": int(total or 0), "items": items}


@router.post("/codes/{code_id}/enable")
async def enable_invite_code(
    code_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    code = await db.get(UserInviteCode, code_id)
    if not code:
        raise HTTPException(status_code=404, detail="邀请码不存在")
    owner = await db.get(User, code.user_id)
    if not owner or not can_user_own_invite_code(owner):
        raise HTTPException(status_code=409, detail="该账号不参与普通用户邀请")
    code.status = "active"
    code.updated_at = now_shanghai()
    _audit(db, admin=admin, request=request, action="enable_user_invite_code", target_type="user_invite_code", target_id=code.id, detail={"invite_code": code.invite_code})
    await db.commit()
    return {"message": "已启用"}


@router.post("/codes/{code_id}/disable")
async def disable_invite_code(
    code_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    code = await db.get(UserInviteCode, code_id)
    if not code:
        raise HTTPException(status_code=404, detail="邀请码不存在")
    owner = await db.get(User, code.user_id)
    if not owner or not can_user_own_invite_code(owner):
        raise HTTPException(status_code=409, detail="该账号不参与普通用户邀请")
    code.status = "inactive"
    code.updated_at = now_shanghai()
    _audit(db, admin=admin, request=request, action="disable_user_invite_code", target_type="user_invite_code", target_id=code.id, detail={"invite_code": code.invite_code})
    await db.commit()
    return {"message": "已停用"}


@router.post("/rewards/{reward_id}/revoke")
async def revoke_reward(
    reward_id: str,
    data: RevokeRewardRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    try:
        reward = await revoke_invite_reward(db, reward_id=reward_id, operator=admin.username, reason=data.reason)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _audit(
        db,
        admin=admin,
        request=request,
        action="revoke_user_invite_reward",
        target_type="user_invite_reward",
        target_id=reward.id,
        detail={"reason": data.reason, "amount": reward.amount_snapshot, "invitee_user_id": reward.invitee_user_id},
    )
    await db.commit()
    return {"message": "已撤销", "id": reward.id}
