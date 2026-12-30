from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.config import serialize_shanghai_datetime
from app.core.auth import get_current_user
from app.core.invitations import (
    build_invite_link,
    can_user_own_invite_code,
    get_invitation_settings,
    get_or_create_user_invite_code,
    release_due_invite_rewards,
    resolve_invite_code,
)
from app.database import get_db
from app.models.invitation import UserInviteRelation, UserInviteReward
from app.models.user import User


router = APIRouter(prefix="/invitations", tags=["用户邀请"])


def _dt(value):
    return serialize_shanghai_datetime(value) if value else None


def _mask_email(email: str | None) -> str | None:
    if not email or "@" not in email:
        return email
    name, domain = email.split("@", 1)
    if len(name) <= 2:
        masked = name[:1] + "*"
    else:
        masked = name[:2] + "***"
    return f"{masked}@{domain}"


@router.get("/codes/{invite_code}/resolve")
async def resolve_public_invite_code(
    invite_code: str,
    db: AsyncSession = Depends(get_db),
):
    resolved = await resolve_invite_code(db, invite_code)
    if not resolved:
        raise HTTPException(status_code=404, detail="邀请码不存在或已停用")
    code, inviter = resolved
    return {
        "invite_code": code.invite_code,
        "inviter_username": inviter.username,
        "status": code.status,
    }


@router.get("/me")
async def get_my_invitation(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not can_user_own_invite_code(user):
        raise HTTPException(status_code=403, detail="当前账号不支持用户邀请")
    await release_due_invite_rewards(db)
    settings = await get_invitation_settings(db)
    code = await get_or_create_user_invite_code(db, user)
    invited_count = await db.scalar(
        select(func.count(UserInviteRelation.id)).where(
            UserInviteRelation.inviter_user_id == user.id,
            UserInviteRelation.status == "valid",
        )
    )
    reward_count = await db.scalar(
        select(func.count(UserInviteReward.id)).where(
            UserInviteReward.inviter_user_id == user.id,
            UserInviteReward.status == "applied",
        )
    )
    reward_amount = await db.scalar(
        select(func.coalesce(func.sum(UserInviteReward.amount_snapshot), 0.0)).where(
            UserInviteReward.inviter_user_id == user.id,
            UserInviteReward.status == "applied",
        )
    )
    active_invite_link = build_invite_link(code.invite_code, request) if code.status == "active" else None
    return {
        "code": {
            "id": code.id,
            "invite_code": code.invite_code,
            "status": code.status,
            "invite_link": active_invite_link,
            "qr_payload": active_invite_link,
            "created_at": _dt(code.created_at),
            "last_used_at": _dt(code.last_used_at),
        },
        "settings": {
            "enabled": settings.enabled,
            "reward_enabled": settings.reward_enabled,
            "reward_amount": settings.reward_amount,
            "daily_reward_limit": settings.daily_reward_limit,
            "allow_org_users": settings.allow_org_users,
        },
        "stats": {
            "invited_count": int(invited_count or 0),
            "reward_count": int(reward_count or 0),
            "reward_amount": float(reward_amount or 0.0),
            "personal_balance": float(user.balance or 0.0),
        },
    }


@router.get("/me/relations")
async def list_my_invite_relations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await release_due_invite_rewards(db)
    total = await db.scalar(
        select(func.count(UserInviteRelation.id)).where(UserInviteRelation.inviter_user_id == user.id)
    )
    result = await db.execute(
        select(UserInviteRelation, User, UserInviteReward)
        .join(User, User.id == UserInviteRelation.invitee_user_id)
        .outerjoin(UserInviteReward, UserInviteReward.relation_id == UserInviteRelation.id)
        .where(UserInviteRelation.inviter_user_id == user.id)
        .order_by(UserInviteRelation.registered_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for relation, invitee, reward in result.all():
        items.append({
            "id": relation.id,
            "invitee_user_id": invitee.id,
            "invitee_username": invitee.username,
            "invitee_email": _mask_email(invitee.email),
            "invite_code": relation.invite_code_snapshot,
            "status": relation.status,
            "registered_at": _dt(relation.registered_at),
            "reward_id": reward.id if reward else None,
            "reward_status": reward.status if reward else None,
            "reward_amount": float(reward.amount_snapshot or 0.0) if reward else 0.0,
            "reward_applied_at": _dt(reward.applied_at) if reward else None,
            "reward_available_at": _dt(reward.available_at) if reward else None,
            "reward_release_condition": reward.release_condition if reward else None,
            "reward_blocked_reason": reward.blocked_reason if reward else None,
            "risk_level": relation.risk_level,
            "risk_score": int(relation.risk_score or 0),
        })
    return {"total": int(total or 0), "items": items}


@router.get("/me/rewards")
async def list_my_invite_rewards(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await release_due_invite_rewards(db)
    invitee_alias = aliased(User)
    total = await db.scalar(
        select(func.count(UserInviteReward.id)).where(UserInviteReward.inviter_user_id == user.id)
    )
    result = await db.execute(
        select(UserInviteReward, invitee_alias)
        .join(invitee_alias, invitee_alias.id == UserInviteReward.invitee_user_id)
        .where(UserInviteReward.inviter_user_id == user.id)
        .order_by(UserInviteReward.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for reward, invitee in result.all():
        items.append({
            "id": reward.id,
            "invitee_user_id": invitee.id,
            "invitee_username": invitee.username,
            "amount": float(reward.amount_snapshot or 0.0),
            "status": reward.status,
            "trigger_type": reward.trigger_type,
            "applied_at": _dt(reward.applied_at),
            "available_at": _dt(reward.available_at),
            "release_condition": reward.release_condition,
            "blocked_reason": reward.blocked_reason,
            "revoked_at": _dt(reward.revoked_at),
            "revoke_reason": reward.revoke_reason,
            "created_at": _dt(reward.created_at),
        })
    return {"total": int(total or 0), "items": items}
