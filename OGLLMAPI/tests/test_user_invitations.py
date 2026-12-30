from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from datetime import timedelta

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def db():
    from app.database import Base
    import app.models.user  # noqa: F401
    import app.models.organization  # noqa: F401
    import app.models.api_key  # noqa: F401
    import app.models.channel  # noqa: F401
    import app.models.published_model  # noqa: F401
    import app.models.channel_cost  # noqa: F401
    import app.models.usage  # noqa: F401
    import app.models.config  # noqa: F401
    import app.models.payment  # noqa: F401
    import app.models.subscription  # noqa: F401
    import app.models.task  # noqa: F401
    import app.models.distribution  # noqa: F401
    import app.models.balance_adjustment  # noqa: F401
    import app.models.invitation  # noqa: F401

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()


async def _create_user(db, user_id, username=None, balance=0.0, role="user"):
    from app.models.user import User

    user = User(
        id=user_id,
        username=username or user_id,
        email=f"{username or user_id}@example.com",
        hashed_password="x",
        role=role,
        balance=balance,
    )
    db.add(user)
    await db.flush()
    return user


async def _set_config(db, key, value):
    from app.models.config import SystemConfig

    db.add(SystemConfig(key=key, value=str(value), description="test"))
    await db.flush()


@pytest.mark.asyncio
async def test_invite_reward_is_applied_once_and_can_be_revoked(db):
    from app.core.invitations import create_invitation_for_register, get_or_create_user_invite_code, revoke_invite_reward
    from app.models.balance_adjustment import BalanceAdjustment
    from app.models.distribution import UserNonCommissionableCredit
    from app.models.invitation import UserInviteRelation, UserInviteReward

    inviter = await _create_user(db, "inviter", balance=1.0)
    invitee = await _create_user(db, "invitee")
    await _set_config(db, "user_invite_reward_amount", "4.5")
    code = await get_or_create_user_invite_code(db, inviter)

    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={"user-agent": "pytest"})
    relation, reward = await create_invitation_for_register(
        db,
        invitee=invitee,
        invite_code=code.invite_code.lower(),
        request=request,
        operator="pytest",
    )

    assert relation.inviter_user_id == inviter.id
    assert relation.invitee_user_id == invitee.id
    assert relation.invite_code_snapshot == code.invite_code
    assert reward.status == "applied"
    assert reward.amount_snapshot == 4.5
    assert inviter.balance == 5.5

    duplicate_relation, duplicate_reward = await create_invitation_for_register(
        db,
        invitee=invitee,
        invite_code=code.invite_code,
        request=request,
        operator="pytest",
    )
    assert duplicate_relation.id == relation.id
    assert duplicate_reward.id == reward.id
    relation_count = await db.scalar(select(func.count(UserInviteRelation.id)).where(UserInviteRelation.invitee_user_id == invitee.id))
    assert relation_count == 1
    reward_count = await db.scalar(select(func.count(UserInviteReward.id)).where(UserInviteReward.relation_id == relation.id))
    assert reward_count == 1
    adjustment = await db.scalar(select(BalanceAdjustment).where(BalanceAdjustment.id == reward.balance_adjustment_id))
    assert adjustment.adjustment_type == "invite_reward"
    assert adjustment.amount == 4.5
    credit = await db.scalar(
        select(UserNonCommissionableCredit).where(
            UserNonCommissionableCredit.user_id == inviter.id,
            UserNonCommissionableCredit.source_type == "invite_reward",
            UserNonCommissionableCredit.source_id == reward.id,
        )
    )
    assert credit.amount_remaining == 4.5

    revoked = await revoke_invite_reward(db, reward_id=reward.id, operator="admin", reason="测试撤销")
    assert revoked.status == "revoked"
    assert inviter.balance == 1.0
    assert credit.amount_remaining == 0.0
    revoke_adjustment = await db.scalar(select(BalanceAdjustment).where(BalanceAdjustment.id == revoked.revoke_adjustment_id))
    assert revoke_adjustment.adjustment_type == "invite_reward_revoke"
    assert revoke_adjustment.direction == "debit"

    from app.api.invitations import list_my_invite_relations

    relation_list = await list_my_invite_relations(page=1, page_size=20, db=db, user=inviter)
    assert relation_list["total"] == 1
    assert relation_list["items"][0]["reward_status"] == "revoked"
    assert relation_list["items"][0]["reward_amount"] == 4.5


@pytest.mark.asyncio
async def test_register_with_invite_code_creates_relation_and_reward(db):
    from app.api.auth import register
    from app.core.invitations import get_or_create_user_invite_code
    from app.models.config import AuditLog
    from app.models.invitation import UserInviteRelation, UserInviteReward
    from app.models.user import User
    from app.schemas.schemas import RegisterRequest

    inviter = await _create_user(db, "inviter-2", username="inviter2")
    await _set_config(db, "allow_register", "true")
    await _set_config(db, "user_invite_reward_amount", "3")
    code = await get_or_create_user_invite_code(db, inviter)
    await db.flush()

    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={})
    payload = RegisterRequest(
        username="newinvitee",
        email="newinvitee@example.com",
        verification_code="123456",
        password="StrongPass1",
        invite_code=code.invite_code,
        accepted_terms=True,
        accepted_privacy=True,
        legal_versions={"terms": "v0.2", "privacy": "v0.2"},
    )

    with patch("app.api.auth.check_rate_limit", AsyncMock(return_value=True)), \
         patch("app.api.auth.verify_register_code", AsyncMock(return_value=None)):
        result = await register(payload, request=request, db=db)

    invitee = await db.scalar(select(User).where(User.username == "newinvitee"))
    relation = await db.scalar(select(UserInviteRelation).where(UserInviteRelation.invitee_user_id == invitee.id))
    reward = await db.scalar(select(UserInviteReward).where(UserInviteReward.relation_id == relation.id))
    refreshed_inviter = await db.get(User, inviter.id)

    assert result["username"] == "newinvitee"
    assert relation.inviter_user_id == inviter.id
    assert reward.status == "applied"
    assert reward.amount_snapshot == 3
    assert refreshed_inviter.balance == 3

    audit = await db.scalar(select(AuditLog).where(AuditLog.action == "self_register"))
    assert "invite_relation_created" in audit.detail


@pytest.mark.asyncio
async def test_admin_users_do_not_participate_in_invite_codes(db):
    from app.api.admin.invitations import get_invitation_overview, list_invite_codes
    from app.core.invitations import get_or_create_user_invite_code, resolve_invite_code
    from app.models.invitation import UserInviteCode

    normal = await _create_user(db, "normal-inviter", username="normal_inviter")
    admin = await _create_user(db, "admin-inviter", username="admin_inviter", role="super_admin")
    normal_code = await get_or_create_user_invite_code(db, normal)

    with pytest.raises(ValueError):
        await get_or_create_user_invite_code(db, admin)

    db.add(UserInviteCode(
        id="admin-code-id",
        user_id=admin.id,
        invite_code="U-ADMIN1",
        status="active",
    ))
    await db.flush()

    assert await resolve_invite_code(db, "U-ADMIN1") is None

    overview = await get_invitation_overview(db=db, _=admin)
    assert overview["total_codes"] == 1
    assert overview["active_codes"] == 1

    page = await list_invite_codes(q=None, status=None, page=1, page_size=20, db=db, _=admin)
    assert page["total"] == 1
    assert [item["invite_code"] for item in page["items"]] == [normal_code.invite_code]


@pytest.mark.asyncio
async def test_invite_daily_limit_delays_rewards_without_manual_review(db):
    from app.core.invitations import create_invitation_for_register, get_or_create_user_invite_code

    inviter = await _create_user(db, "daily-inviter")
    invitee1 = await _create_user(db, "daily-invitee-1")
    invitee2 = await _create_user(db, "daily-invitee-2")
    await _set_config(db, "user_invite_daily_reward_limit", "1")
    await _set_config(db, "user_invite_reward_amount", "3")
    code = await get_or_create_user_invite_code(db, inviter)
    request = SimpleNamespace(client=SimpleNamespace(host="10.0.0.1"), headers={"user-agent": "pytest"})

    _, reward1 = await create_invitation_for_register(db, invitee=invitee1, invite_code=code.invite_code, request=request)
    _, reward2 = await create_invitation_for_register(db, invitee=invitee2, invite_code=code.invite_code, request=request)

    assert reward1.status == "applied"
    assert reward2.status == "pending"
    assert reward2.available_at is not None
    assert "每日自动入账上限" in reward2.blocked_reason
    assert inviter.balance == 3


@pytest.mark.asyncio
async def test_high_volume_invites_wait_for_real_usage_before_release(db):
    from app.config import now_shanghai
    from app.core.invitations import create_invitation_for_register, get_or_create_user_invite_code, release_due_invite_rewards
    from app.models.usage import UsageLog

    inviter = await _create_user(db, "volume-inviter")
    invitee1 = await _create_user(db, "volume-invitee-1")
    invitee2 = await _create_user(db, "volume-invitee-2")
    await _set_config(db, "user_invite_risk_control_enabled", "false")
    await _set_config(db, "user_invite_daily_reward_limit", "100")
    await _set_config(db, "user_invite_high_volume_threshold", "2")
    await _set_config(db, "user_invite_high_volume_require_activity", "true")
    await _set_config(db, "user_invite_pending_delay_hours", "1")
    code = await get_or_create_user_invite_code(db, inviter)
    request = SimpleNamespace(client=SimpleNamespace(host="10.0.0.10"), headers={"user-agent": "pytest"})

    _, reward1 = await create_invitation_for_register(db, invitee=invitee1, invite_code=code.invite_code, request=request)
    _, reward2 = await create_invitation_for_register(db, invitee=invitee2, invite_code=code.invite_code, request=request)
    reward2.available_at = now_shanghai() - timedelta(minutes=1)
    await db.flush()

    assert reward1.status == "applied"
    assert reward2.status == "pending"
    assert reward2.release_condition == "usage_or_recharge"
    assert "高频邀请验证" in reward2.blocked_reason
    assert inviter.balance == 3

    pending_available_at = reward2.available_at
    released = await release_due_invite_rewards(db)
    assert released == 0
    assert reward2.status == "pending"
    assert reward2.available_at == pending_available_at

    db.add(UsageLog(
        request_id="volume-usage-1",
        api_key_id="api-key-volume",
        user_id=invitee2.id,
        org_id=None,
        model="test-model",
        upstream_model="test-model",
        request_type="chat",
        charge=0.1,
        cost=0.01,
        charge_source="balance",
        status="success",
        created_at=now_shanghai(),
    ))
    reward2.available_at = now_shanghai() - timedelta(minutes=1)
    await db.flush()

    released = await release_due_invite_rewards(db)
    assert released == 1
    assert reward2.status == "applied"
    assert reward2.release_condition is None
    assert inviter.balance == 6


@pytest.mark.asyncio
async def test_invite_risk_control_blocks_high_risk_device_batch(db):
    from app.core.invitations import create_invitation_for_register, get_or_create_user_invite_code
    from app.models.invitation import UserInviteRelation

    inviter = await _create_user(db, "risk-inviter")
    invitee1 = await _create_user(db, "risk-invitee-1")
    invitee2 = await _create_user(db, "risk-invitee-2")
    await _set_config(db, "user_invite_device_day_limit", "2")
    await _set_config(db, "user_invite_high_risk_score", "30")
    await _set_config(db, "user_invite_medium_risk_score", "20")
    code = await get_or_create_user_invite_code(db, inviter)
    request = SimpleNamespace(client=SimpleNamespace(host="10.0.0.2"), headers={"user-agent": "pytest"})

    _, reward1 = await create_invitation_for_register(
        db,
        invitee=invitee1,
        invite_code=code.invite_code,
        request=request,
        device_fingerprint_hash="devicehash-risk-test",
    )
    relation2, reward2 = await create_invitation_for_register(
        db,
        invitee=invitee2,
        invite_code=code.invite_code,
        request=request,
        device_fingerprint_hash="devicehash-risk-test",
    )

    assert reward1.status == "applied"
    assert reward2.status == "blocked"
    assert relation2.risk_level == "high"
    assert relation2.risk_score >= 30
    assert "同设备" in (relation2.risk_reasons or "")
    refreshed_relation = await db.scalar(select(UserInviteRelation).where(UserInviteRelation.id == relation2.id))
    assert refreshed_relation.device_fingerprint_hash == "devicehash-risk-test"
    assert inviter.balance == 3


@pytest.mark.asyncio
async def test_disabled_invite_code_hides_user_link(db):
    from app.api.invitations import get_my_invitation
    from app.core.invitations import get_or_create_user_invite_code

    user = await _create_user(db, "disabled-code-user")
    code = await get_or_create_user_invite_code(db, user)
    code.status = "inactive"
    await db.flush()

    request = SimpleNamespace(url=SimpleNamespace(scheme="http", netloc="testserver"))
    summary = await get_my_invitation(request=request, db=db, user=user)

    assert summary["code"]["status"] == "inactive"
    assert summary["code"]["invite_link"] is None
    assert summary["code"]["qr_payload"] is None
