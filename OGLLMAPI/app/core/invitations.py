from __future__ import annotations

import json
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import quote

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.core.auth import get_request_client_ip
from app.core.distribution import add_non_commissionable_credit
from app.models.balance_adjustment import BalanceAdjustment
from app.models.config import SystemConfig
from app.models.distribution import UserNonCommissionableCredit
from app.models.invitation import UserInviteCode, UserInviteRelation, UserInviteReward
from app.models.payment import Payment
from app.models.usage import UsageLog
from app.models.user import User


ACTIVE = "active"
REWARD_STATUS_APPLIED = "applied"
REWARD_STATUS_PENDING = "pending"
REWARD_STATUS_BLOCKED = "blocked"
REWARD_STATUS_REVOKED = "revoked"
RELEASE_CONDITION_TIME_ONLY = "time_only"
RELEASE_CONDITION_USAGE_OR_RECHARGE = "usage_or_recharge"
HIGH_VOLUME_VERIFY_REASON = "达到高频邀请验证阈值，等待被邀请用户首次成功调用或充值后发放"
INVITE_CODE_PREFIX = "U"
INVITE_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
TEMP_EMAIL_DOMAINS = {
    "10minutemail.com",
    "guerrillamail.com",
    "mailinator.com",
    "moakt.com",
    "temp-mail.org",
    "tempmail.com",
    "yopmail.com",
}

DEFAULT_INVITE_SETTINGS = {
    "user_invite_enabled": "true",
    "user_invite_reward_enabled": "true",
    "user_invite_reward_amount": "3",
    "user_invite_reward_trigger": "register_success",
    "user_invite_daily_reward_limit": "5",
    "user_invite_allow_org_users": "true",
    "user_invite_risk_control_enabled": "true",
    "user_invite_pending_delay_hours": "24",
    "user_invite_high_volume_threshold": "10",
    "user_invite_high_volume_require_activity": "true",
    "user_invite_medium_risk_score": "30",
    "user_invite_high_risk_score": "60",
    "user_invite_ip_hour_limit": "3",
    "user_invite_ip_day_limit": "5",
    "user_invite_device_day_limit": "3",
    "user_invite_inviter_hour_limit": "5",
    "user_invite_inviter_day_limit": "20",
    "user_invite_domain_day_limit": "10",
}


@dataclass(frozen=True)
class InvitationSettings:
    enabled: bool
    reward_enabled: bool
    reward_amount: float
    reward_trigger: str
    daily_reward_limit: int
    allow_org_users: bool
    risk_control_enabled: bool
    pending_delay_hours: int
    high_volume_threshold: int
    high_volume_require_activity: bool
    medium_risk_score: int
    high_risk_score: int
    ip_hour_limit: int
    ip_day_limit: int
    device_day_limit: int
    inviter_hour_limit: int
    inviter_day_limit: int
    domain_day_limit: int


@dataclass(frozen=True)
class InvitationRisk:
    score: int
    level: str
    reasons: list[str]


def normalize_invite_code(invite_code: str | None) -> str:
    return (invite_code or "").strip().upper()


def can_user_own_invite_code(user: User) -> bool:
    """Only normal login users participate in user-growth invites."""
    return getattr(user, "role", None) == "user"


def build_invite_link(invite_code: str, request=None) -> str:
    path = f"/#/login?mode=register&invite={quote(invite_code)}"
    if request is None:
        return path
    base_url = f"{request.url.scheme}://{request.url.netloc}"
    return f"{base_url}{path}"


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _as_float(value: str | None, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: str | None, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


async def _get_config_value(db: AsyncSession, key: str) -> str:
    value = await db.scalar(select(SystemConfig.value).where(SystemConfig.key == key))
    return value if value is not None else DEFAULT_INVITE_SETTINGS[key]


async def get_invitation_settings(db: AsyncSession) -> InvitationSettings:
    values = {key: await _get_config_value(db, key) for key in DEFAULT_INVITE_SETTINGS}
    return InvitationSettings(
        enabled=_as_bool(values["user_invite_enabled"], True),
        reward_enabled=_as_bool(values["user_invite_reward_enabled"], True),
        reward_amount=max(0.0, round(_as_float(values["user_invite_reward_amount"], 3.0), 2)),
        reward_trigger=values["user_invite_reward_trigger"] or "register_success",
        daily_reward_limit=max(0, _as_int(values["user_invite_daily_reward_limit"], 5)),
        allow_org_users=_as_bool(values["user_invite_allow_org_users"], True),
        risk_control_enabled=_as_bool(values["user_invite_risk_control_enabled"], True),
        pending_delay_hours=max(1, _as_int(values["user_invite_pending_delay_hours"], 24)),
        high_volume_threshold=max(0, _as_int(values["user_invite_high_volume_threshold"], 10)),
        high_volume_require_activity=_as_bool(values["user_invite_high_volume_require_activity"], True),
        medium_risk_score=max(0, _as_int(values["user_invite_medium_risk_score"], 30)),
        high_risk_score=max(0, _as_int(values["user_invite_high_risk_score"], 60)),
        ip_hour_limit=max(1, _as_int(values["user_invite_ip_hour_limit"], 3)),
        ip_day_limit=max(1, _as_int(values["user_invite_ip_day_limit"], 5)),
        device_day_limit=max(1, _as_int(values["user_invite_device_day_limit"], 3)),
        inviter_hour_limit=max(1, _as_int(values["user_invite_inviter_hour_limit"], 5)),
        inviter_day_limit=max(1, _as_int(values["user_invite_inviter_day_limit"], 20)),
        domain_day_limit=max(1, _as_int(values["user_invite_domain_day_limit"], 10)),
    )


async def generate_user_invite_code(db: AsyncSession) -> str:
    for _ in range(20):
        suffix = "".join(random.choice(INVITE_CODE_ALPHABET) for _ in range(6))
        invite_code = f"{INVITE_CODE_PREFIX}-{suffix}"
        exists = await db.scalar(select(func.count(UserInviteCode.id)).where(UserInviteCode.invite_code == invite_code))
        if not exists:
            return invite_code
    raise RuntimeError("failed to generate unique invite_code")


async def get_or_create_user_invite_code(db: AsyncSession, user: User) -> UserInviteCode:
    if not can_user_own_invite_code(user):
        raise ValueError("invite_code_not_available_for_admin")
    code = await db.scalar(select(UserInviteCode).where(UserInviteCode.user_id == user.id))
    if code:
        return code
    code = UserInviteCode(
        id=str(uuid.uuid4()),
        user_id=user.id,
        invite_code=await generate_user_invite_code(db),
        status=ACTIVE,
    )
    db.add(code)
    await db.flush()
    return code


async def resolve_invite_code(
    db: AsyncSession,
    invite_code: str | None,
    *,
    touch_last_used: bool = False,
) -> tuple[UserInviteCode, User] | None:
    settings = await get_invitation_settings(db)
    code_value = normalize_invite_code(invite_code)
    if not settings.enabled or not code_value:
        return None
    result = await db.execute(
        select(UserInviteCode, User)
        .join(User, User.id == UserInviteCode.user_id)
        .where(
            UserInviteCode.invite_code == code_value,
            UserInviteCode.status == ACTIVE,
            User.is_active == True,
            User.role == "user",
        )
    )
    row = result.first()
    if not row:
        return None
    code, inviter = row
    if inviter.org_id and not settings.allow_org_users:
        return None
    if touch_last_used:
        code.last_used_at = now_shanghai()
        await db.flush()
    return code, inviter


async def _daily_applied_reward_count(db: AsyncSession, inviter_user_id: str, now: datetime) -> int:
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    count = await db.scalar(
        select(func.count(UserInviteReward.id)).where(
            UserInviteReward.inviter_user_id == inviter_user_id,
            UserInviteReward.status == REWARD_STATUS_APPLIED,
            UserInviteReward.applied_at >= day_start,
        )
    )
    return int(count or 0)


def _email_domain(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    return email.rsplit("@", 1)[1].strip().lower() or None


def _normalize_device_hash(value: str | None) -> str | None:
    value = (value or "").strip()
    if len(value) < 8 or len(value) > 128:
        return None
    return value


def _risk_reason_payload(reasons: list[str]) -> str | None:
    return json.dumps(reasons, ensure_ascii=False) if reasons else None


async def _relation_count_since(db: AsyncSession, *, since: datetime, **filters) -> int:
    conditions = [UserInviteRelation.registered_at >= since]
    for field, value in filters.items():
        if value is None:
            return 0
        conditions.append(getattr(UserInviteRelation, field) == value)
    count = await db.scalar(select(func.count(UserInviteRelation.id)).where(*conditions))
    return int(count or 0)


async def _daily_invite_relation_count(db: AsyncSession, inviter_user_id: str, now: datetime) -> int:
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return await _relation_count_since(db, since=day_start, inviter_user_id=inviter_user_id)


async def _invitee_has_qualifying_activity(db: AsyncSession, invitee_user_id: str) -> bool:
    usage_exists = await db.scalar(
        select(UsageLog.id)
        .where(
            UsageLog.user_id == invitee_user_id,
            UsageLog.status == "success",
            UsageLog.charge > 0,
        )
        .limit(1)
    )
    if usage_exists:
        return True

    paid_exists = await db.scalar(
        select(Payment.id)
        .where(
            Payment.user_id == invitee_user_id,
            Payment.status == "paid",
            Payment.amount > 0,
        )
        .limit(1)
    )
    return bool(paid_exists)


async def _requires_high_volume_activity_verification(
    db: AsyncSession,
    *,
    inviter_user_id: str,
    now: datetime,
    settings: InvitationSettings,
) -> bool:
    if not settings.high_volume_require_activity or settings.high_volume_threshold <= 0:
        return False
    invited_today = await _daily_invite_relation_count(db, inviter_user_id, now)
    return invited_today >= settings.high_volume_threshold


async def evaluate_invitation_risk(
    db: AsyncSession,
    *,
    inviter: User,
    invitee: User,
    client_ip: str | None,
    device_fingerprint_hash: str | None,
    now: datetime,
    settings: InvitationSettings,
) -> InvitationRisk:
    if not settings.risk_control_enabled:
        return InvitationRisk(score=0, level="normal", reasons=[])

    score = 0
    reasons: list[str] = []
    hour_ago = now - timedelta(hours=1)
    day_ago = now - timedelta(hours=24)
    email_domain = _email_domain(invitee.email)

    if client_ip:
        ip_hour_count = await _relation_count_since(db, since=hour_ago, client_ip=client_ip)
        if ip_hour_count >= settings.ip_hour_limit:
            score += 25
            reasons.append(f"同 IP 1 小时注册 {ip_hour_count} 个")
        ip_day_count = await _relation_count_since(db, since=day_ago, client_ip=client_ip)
        if ip_day_count >= settings.ip_day_limit:
            score += 30
            reasons.append(f"同 IP 24 小时注册 {ip_day_count} 个")
        same_inviter_ip_count = await _relation_count_since(
            db,
            since=day_ago,
            inviter_user_id=inviter.id,
            client_ip=client_ip,
        )
        if same_inviter_ip_count >= 2:
            score += 15
            reasons.append(f"同邀请人同 IP 24 小时注册 {same_inviter_ip_count} 个")

    if device_fingerprint_hash:
        device_day_count = await _relation_count_since(
            db,
            since=day_ago,
            device_fingerprint_hash=device_fingerprint_hash,
        )
        if device_day_count >= settings.device_day_limit:
            score += 35
            reasons.append(f"同设备 24 小时注册 {device_day_count} 个")

    inviter_hour_count = await _relation_count_since(db, since=hour_ago, inviter_user_id=inviter.id)
    if inviter_hour_count >= settings.inviter_hour_limit:
        score += 25
        reasons.append(f"同邀请人 1 小时邀请 {inviter_hour_count} 个")
    inviter_day_count = await _relation_count_since(db, since=day_ago, inviter_user_id=inviter.id)
    if inviter_day_count >= settings.inviter_day_limit:
        score += 30
        reasons.append(f"同邀请人 24 小时邀请 {inviter_day_count} 个")

    if email_domain:
        domain_day_count = await _relation_count_since(db, since=day_ago, email_domain=email_domain)
        if domain_day_count >= settings.domain_day_limit:
            score += 15
            reasons.append(f"同邮箱域名 24 小时注册 {domain_day_count} 个")
        if email_domain in TEMP_EMAIL_DOMAINS:
            score += 60
            reasons.append(f"临时邮箱域名 {email_domain}")

    if score >= settings.high_risk_score:
        level = "high"
    elif score >= settings.medium_risk_score:
        level = "suspicious"
    else:
        level = "normal"
    return InvitationRisk(score=score, level=level, reasons=reasons)


async def _apply_invite_reward_balance(
    db: AsyncSession,
    *,
    reward: UserInviteReward,
    inviter_user_id: str,
    invitee: User,
    operator: str,
    now: datetime,
) -> UserInviteReward:
    locked_inviter = await db.scalar(select(User).where(User.id == inviter_user_id).with_for_update())
    if not locked_inviter:
        return reward
    amount = round(float(reward.amount_snapshot or 0.0), 6)
    if amount <= 0:
        reward.status = REWARD_STATUS_BLOCKED
        reward.blocked_reason = "奖励金额无效"
        return reward

    balance_before = float(locked_inviter.balance or 0.0)
    balance_after = round(balance_before + amount, 6)
    locked_inviter.balance = balance_after
    adjustment_id = str(uuid.uuid4())
    db.add(BalanceAdjustment(
        id=adjustment_id,
        user_id=locked_inviter.id,
        adjustment_type="invite_reward",
        direction="credit",
        amount=amount,
        balance_before=balance_before,
        balance_after=balance_after,
        status="applied",
        reason=f"用户邀请注册奖励：{invitee.username}",
        source="user_invite",
        operator=operator,
        created_at=now,
    ))
    reward.status = REWARD_STATUS_APPLIED
    reward.balance_adjustment_id = adjustment_id
    reward.applied_at = now
    reward.available_at = None
    reward.release_condition = None
    reward.blocked_reason = None
    await add_non_commissionable_credit(
        db,
        user_id=locked_inviter.id,
        amount=amount,
        source_type="invite_reward",
        source_id=reward.id,
    )
    await db.flush()
    return reward


async def release_due_invite_rewards(db: AsyncSession, *, limit: int = 100, operator: str = "invite_reward_release") -> int:
    """释放到期的延迟奖励；由用户侧/后台读取时顺手触发，避免引入人工审核负担。"""

    now = now_shanghai()
    rows = (
        await db.execute(
            select(UserInviteReward, User)
            .join(User, User.id == UserInviteReward.invitee_user_id)
            .where(
                UserInviteReward.status == REWARD_STATUS_PENDING,
                UserInviteReward.available_at.is_not(None),
                UserInviteReward.available_at <= now,
            )
            .order_by(UserInviteReward.available_at.asc(), UserInviteReward.created_at.asc())
            .limit(limit)
            .with_for_update()
        )
    ).all()
    released = 0
    settings = await get_invitation_settings(db)
    for reward, invitee in rows:
        if reward.release_condition == RELEASE_CONDITION_USAGE_OR_RECHARGE:
            if not await _invitee_has_qualifying_activity(db, reward.invitee_user_id):
                reward.blocked_reason = HIGH_VOLUME_VERIFY_REASON
                continue
        if settings.daily_reward_limit > 0:
            applied_count = await _daily_applied_reward_count(db, reward.inviter_user_id, now)
            if applied_count >= settings.daily_reward_limit:
                reward.available_at = now + timedelta(hours=settings.pending_delay_hours)
                reward.blocked_reason = "达到每日自动入账上限，继续延迟发放"
                continue
        await _apply_invite_reward_balance(
            db,
            reward=reward,
            inviter_user_id=reward.inviter_user_id,
            invitee=invitee,
            operator=operator,
            now=now,
        )
        released += 1
    await db.flush()
    return released


async def create_invitation_for_register(
    db: AsyncSession,
    *,
    invitee: User,
    invite_code: str | None,
    request=None,
    device_fingerprint_hash: str | None = None,
    operator: str = "self_register",
) -> tuple[UserInviteRelation | None, UserInviteReward | None]:
    resolved = await resolve_invite_code(db, invite_code, touch_last_used=True)
    if not resolved:
        return None, None

    code, inviter = resolved
    if inviter.id == invitee.id:
        return None, None
    settings = await get_invitation_settings(db)

    existing = await db.scalar(select(UserInviteRelation).where(UserInviteRelation.invitee_user_id == invitee.id))
    if existing:
        reward = await db.scalar(select(UserInviteReward).where(UserInviteReward.relation_id == existing.id))
        return existing, reward

    now = now_shanghai()
    client_ip = get_request_client_ip(request) if request else None
    device_hash = _normalize_device_hash(device_fingerprint_hash)
    email_domain = _email_domain(invitee.email)
    relation = UserInviteRelation(
        id=str(uuid.uuid4()),
        inviter_user_id=inviter.id,
        invitee_user_id=invitee.id,
        invite_code_id=code.id,
        invite_code_snapshot=code.invite_code,
        status="valid",
        registered_at=now,
        client_ip=client_ip,
        user_agent=(request.headers.get("user-agent")[:500] if request and request.headers else None),
        device_fingerprint_hash=device_hash,
        email_domain=email_domain,
        created_at=now,
    )
    db.add(relation)
    await db.flush()

    risk = await evaluate_invitation_risk(
        db,
        inviter=inviter,
        invitee=invitee,
        client_ip=client_ip,
        device_fingerprint_hash=device_hash,
        now=now,
        settings=settings,
    )
    relation.risk_score = risk.score
    relation.risk_level = risk.level
    relation.risk_reasons = _risk_reason_payload(risk.reasons)

    if not settings.reward_enabled or settings.reward_amount <= 0:
        return relation, None

    reward_id = str(uuid.uuid4())
    base_reward = UserInviteReward(
        id=reward_id,
        relation_id=relation.id,
        inviter_user_id=inviter.id,
        invitee_user_id=invitee.id,
        trigger_type=settings.reward_trigger,
        amount_snapshot=settings.reward_amount,
        created_at=now,
    )

    if risk.level == "high":
        base_reward.status = REWARD_STATUS_BLOCKED
        base_reward.blocked_reason = "; ".join(risk.reasons) or "高风险邀请"
        db.add(base_reward)
        await db.flush()
        return relation, base_reward

    if await _requires_high_volume_activity_verification(
        db,
        inviter_user_id=inviter.id,
        now=now,
        settings=settings,
    ):
        base_reward.status = REWARD_STATUS_PENDING
        base_reward.available_at = now + timedelta(hours=settings.pending_delay_hours)
        base_reward.release_condition = RELEASE_CONDITION_USAGE_OR_RECHARGE
        base_reward.blocked_reason = HIGH_VOLUME_VERIFY_REASON
        db.add(base_reward)
        await db.flush()
        return relation, base_reward

    if settings.daily_reward_limit > 0:
        applied_count = await _daily_applied_reward_count(db, inviter.id, now)
        if applied_count >= settings.daily_reward_limit:
            base_reward.status = REWARD_STATUS_PENDING
            base_reward.available_at = now + timedelta(hours=settings.pending_delay_hours)
            base_reward.release_condition = RELEASE_CONDITION_TIME_ONLY
            base_reward.blocked_reason = "达到每日自动入账上限，延迟发放"
            db.add(base_reward)
            await db.flush()
            return relation, base_reward

    if risk.level == "suspicious":
        base_reward.status = REWARD_STATUS_PENDING
        base_reward.available_at = now + timedelta(hours=settings.pending_delay_hours)
        base_reward.release_condition = RELEASE_CONDITION_TIME_ONLY
        base_reward.blocked_reason = "; ".join(risk.reasons) or "可疑邀请，延迟发放"
        db.add(base_reward)
        await db.flush()
        return relation, base_reward

    db.add(base_reward)
    await db.flush()
    reward = await _apply_invite_reward_balance(
        db,
        reward=base_reward,
        inviter_user_id=inviter.id,
        invitee=invitee,
        operator=operator,
        now=now,
    )
    return relation, reward


async def revoke_invite_reward(
    db: AsyncSession,
    *,
    reward_id: str,
    operator: str,
    reason: str,
) -> UserInviteReward:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("撤销原因不能为空")
    reward = await db.scalar(select(UserInviteReward).where(UserInviteReward.id == reward_id).with_for_update())
    if not reward:
        raise ValueError("邀请奖励不存在")
    if reward.status != REWARD_STATUS_APPLIED:
        raise ValueError("只有已入账的邀请奖励可以撤销")

    inviter = await db.scalar(select(User).where(User.id == reward.inviter_user_id).with_for_update())
    if not inviter:
        raise ValueError("邀请人不存在")
    amount = float(reward.amount_snapshot or 0.0)
    balance_before = float(inviter.balance or 0.0)
    if balance_before + 1e-9 < amount:
        raise ValueError("邀请人当前余额不足，无法撤销该奖励")

    now = now_shanghai()
    balance_after = round(balance_before - amount, 6)
    inviter.balance = balance_after
    adjustment_id = str(uuid.uuid4())
    db.add(BalanceAdjustment(
        id=adjustment_id,
        user_id=inviter.id,
        adjustment_type="invite_reward_revoke",
        direction="debit",
        amount=amount,
        balance_before=balance_before,
        balance_after=balance_after,
        status="applied",
        reason=f"撤销邀请奖励：{reason}",
        source="user_invite",
        operator=operator,
        created_at=now,
    ))
    reward.status = "revoked"
    reward.revoked_at = now
    reward.revoke_reason = reason
    reward.revoke_adjustment_id = adjustment_id
    credit = await db.scalar(
        select(UserNonCommissionableCredit).where(
            UserNonCommissionableCredit.user_id == inviter.id,
            UserNonCommissionableCredit.source_type == "invite_reward",
            UserNonCommissionableCredit.source_id == reward.id,
        )
    )
    if credit:
        credit.amount_remaining = 0.0
    await db.flush()
    return reward
