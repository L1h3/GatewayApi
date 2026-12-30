import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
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
    import app.models.payment  # noqa: F401
    import app.models.config  # noqa: F401
    import app.models.subscription  # noqa: F401
    import app.models.task  # noqa: F401
    import app.models.distribution  # noqa: F401

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()


async def _create_user(db, user_id="user-1", role="user", distribution_role=None):
    from app.models.user import User

    user = User(
        id=user_id,
        username=user_id,
        email=f"{user_id}@example.com",
        hashed_password="x",
        role=role,
        distribution_role=distribution_role,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_source(db, source_type="partner_channel", rate=0.2, name="source", ref_code=None):
    from app.models.distribution import DistributionCode, DistributionSource

    source = DistributionSource(
        id=str(uuid.uuid4()),
        type=source_type,
        name=name,
        commission_rate=None,
        status="active",
        created_by="admin",
    )
    db.add(source)
    await db.flush()
    code = DistributionCode(
        id=str(uuid.uuid4()),
        source_id=source.id,
        ref_code=ref_code or ("P-ABCDEF" if source_type == "partner_channel" else "S-ABCDEF"),
        status="active",
        landing_path="/#/login?mode=register",
        created_by="admin",
    )
    db.add(code)
    await db.flush()
    return source, code


async def _create_settlement(db, source, period="2026-05", amount=120.0, status="confirmed"):
    from app.models.distribution import DistributionSettlement

    settlement = DistributionSettlement(
        id=str(uuid.uuid4()),
        source_id=source.id,
        period=period,
        revenue_amount=amount,
        commission_rate=1.0,
        commission_amount=amount,
        adjustment_amount=0.0,
        final_amount=amount,
        carry_in_amount=0.0,
        carry_out_amount=0.0,
        payable_amount=amount,
        minimum_payout_amount=100.0,
        status=status,
        generated_by="admin",
    )
    db.add(settlement)
    await db.flush()
    return settlement


async def _add_attachment(db, settlement, attachment_type="payment_voucher", file_name="voucher.pdf"):
    from app.models.distribution import DistributionSettlementAttachment

    attachment = DistributionSettlementAttachment(
        id=str(uuid.uuid4()),
        settlement_id=settlement.id,
        attachment_type=attachment_type,
        file_name=file_name,
        storage_path=f"/tmp/{file_name}",
        content_type="application/pdf",
        file_size=10,
        uploaded_by="admin",
    )
    db.add(attachment)
    await db.flush()
    return attachment


@pytest.mark.asyncio
async def test_register_attribution_and_non_commissionable_pool(db):
    from app.core.distribution import (
        bind_user_to_ref_code,
        consume_non_commissionable_credit,
        add_non_commissionable_credit,
        manual_delete_user_attribution,
    )
    from app.api.admin.distribution import list_attributions
    from app.api.admin.distribution import delete_source, list_sources
    from app.models.distribution import DistributionSource, UserAttribution, UserAttributionHistory
    from fastapi import HTTPException
    from sqlalchemy import select

    user = await _create_user(db)
    await _create_user(db, "plain-user")
    source, code = await _create_source(db, "partner_channel")

    attribution = await bind_user_to_ref_code(
        db,
        user_id=user.id,
        ref_code=code.ref_code.lower(),
        operator="self_register",
        reason="register",
    )
    assert attribution.current_source_id == source.id
    attribution_list = await list_attributions(q=None, source_id=None, source_type=None, page=1, page_size=20, db=db, _=None)
    assert attribution_list["total"] == 1
    assert [item["user_id"] for item in attribution_list["items"]] == [user.id]
    request = SimpleNamespace(headers={}, url=SimpleNamespace(scheme="http", netloc="test"))
    source_list = await list_sources(request=request, q=None, type=None, status=None, db=db, _=None)
    source_item = next(item for item in source_list if item["id"] == source.id)
    assert source_item["can_delete"] is False
    assert "当前归因用户" in source_item["delete_block_reason"]
    assert source_item["delete_blockers"][0]["key"] == "current_attributions"
    assert "用户归因" in source_item["delete_blockers"][0]["action"]
    with pytest.raises(HTTPException) as exc_info:
        await delete_source(source.id, db=db, admin=user)
    assert exc_info.value.status_code == 409
    assert "当前归因用户" in exc_info.value.detail["message"]
    assert exc_info.value.detail["blockers"][0]["key"] == "current_attributions"
    histories = (await db.execute(select(UserAttributionHistory).where(UserAttributionHistory.user_id == user.id))).scalars().all()
    assert len(histories) == 1
    assert histories[0].change_type == "auto_register"

    await add_non_commissionable_credit(
        db,
        user_id=user.id,
        amount=5.0,
        source_type="experience_gift",
        source_id="gift-1",
    )
    assert await consume_non_commissionable_credit(db, user.id, 2.0) == 2.0
    assert await consume_non_commissionable_credit(db, user.id, 8.0) == 3.0

    await manual_delete_user_attribution(db, user_id=user.id, operator="admin", reason="清理测试归因")
    assert await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user.id)) is None
    attribution_list = await list_attributions(q=None, source_id=None, source_type=None, page=1, page_size=20, db=db, _=None)
    assert attribution_list["total"] == 0
    source_list = await list_sources(request=request, q=None, type=None, status=None, db=db, _=None)
    source_item = next(item for item in source_list if item["id"] == source.id)
    assert source_item["can_delete"] is True
    assert source_item["delete_block_reason"] == ""
    assert source_item["delete_cleanups"][0]["key"] == "attribution_history"
    assert source_item["delete_cleanups"][0]["count"] == 2
    histories = (await db.execute(select(UserAttributionHistory).where(UserAttributionHistory.user_id == user.id).order_by(UserAttributionHistory.created_at.asc()))).scalars().all()
    assert [h.change_type for h in histories] == ["auto_register", "manual_unbind"]

    await delete_source(source.id, db=db, admin=user)
    await db.flush()
    assert await db.scalar(select(DistributionSource).where(DistributionSource.id == source.id)) is None
    assert await db.scalar(select(UserAttributionHistory).where(UserAttributionHistory.user_id == user.id)) is None


@pytest.mark.asyncio
async def test_inactive_or_deleted_ref_code_does_not_bind_attribution(db):
    from app.core.distribution import bind_user_to_ref_code, resolve_active_ref_code
    from app.models.distribution import UserAttribution, UserAttributionHistory
    from sqlalchemy import select

    user = await _create_user(db, "inactive-ref-user")
    source, code = await _create_source(db, "partner_channel")

    code.status = "inactive"
    await db.flush()
    assert await resolve_active_ref_code(db, code.ref_code) is None
    assert await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="self_register") is None
    assert await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user.id)) is None
    assert await db.scalar(select(UserAttributionHistory).where(UserAttributionHistory.user_id == user.id)) is None

    code.status = "active"
    source.status = "inactive"
    await db.flush()
    assert await resolve_active_ref_code(db, code.ref_code) is None
    assert await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="self_register") is None
    assert await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user.id)) is None

    source.status = "active"
    await db.delete(code)
    await db.flush()
    assert await resolve_active_ref_code(db, code.ref_code) is None
    assert await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="self_register") is None
    assert await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user.id)) is None


@pytest.mark.asyncio
async def test_distribution_roles_limit_sources_and_reports(db):
    from app.api.admin.distribution import list_sources, partner_revenue_report, sales_performance_report
    from app.config import now_shanghai
    from app.core.distribution import bind_user_to_ref_code, create_api_usage_revenue_event, create_sales_recharge_event
    from app.core.distribution_access import (
        DISTRIBUTION_ROLE_CHANNEL_ADMIN,
        DISTRIBUTION_ROLE_CHANNEL_OWNER,
        DISTRIBUTION_ROLE_SALES_REP,
        build_distribution_access_context,
    )
    from app.models.distribution import DistributionUserRole
    from app.models.payment import Payment
    from app.models.published_model import PublishedModel
    from app.models.usage import UsageLog
    from fastapi import HTTPException

    owner = await _create_user(db, "channel-owner")
    channel_admin = await _create_user(db, "channel-admin")
    sales_account = await _create_user(db, "sales-account")
    partner_a, partner_a_code = await _create_source(db, "partner_channel", name="Partner A", ref_code="P-AAAAAA")
    partner_b, partner_b_code = await _create_source(db, "partner_channel", name="Partner B", ref_code="P-BBBBBB")
    sales_source, sales_code = await _create_source(db, "sales_rep", name="Sales A", ref_code="S-AAAAAA")

    db.add_all([
        DistributionUserRole(user_id=owner.id, role_code=DISTRIBUTION_ROLE_CHANNEL_OWNER, source_id=partner_a.id, source_type="partner_channel", status="active"),
        DistributionUserRole(user_id=channel_admin.id, role_code=DISTRIBUTION_ROLE_CHANNEL_ADMIN, source_id=None, source_type=None, status="active"),
        DistributionUserRole(user_id=sales_account.id, role_code=DISTRIBUTION_ROLE_SALES_REP, source_id=sales_source.id, source_type="sales_rep", status="active"),
    ])

    partner_user_a = await _create_user(db, "partner-user-a")
    partner_user_b = await _create_user(db, "partner-user-b")
    sales_user = await _create_user(db, "sales-user")
    await bind_user_to_ref_code(db, user_id=partner_user_a.id, ref_code=partner_a_code.ref_code, operator="test")
    await bind_user_to_ref_code(db, user_id=partner_user_b.id, ref_code=partner_b_code.ref_code, operator="test")
    await bind_user_to_ref_code(db, user_id=sales_user.id, ref_code=sales_code.ref_code, operator="test")

    db.add(PublishedModel(
        id=str(uuid.uuid4()),
        model_id="role-scope-model",
        display_name="role-scope-model",
        category="chat",
        distribution_commission_cap_rate=0.1,
        is_published=True,
    ))
    await db.flush()

    for request_id, user, charge in (("req-role-a", partner_user_a, 10.0), ("req-role-b", partner_user_b, 20.0)):
        usage = UsageLog(
            id=str(uuid.uuid4()),
            request_id=request_id,
            api_key_id=f"key-{request_id}",
            user_id=user.id,
            model="role-scope-model",
            upstream_model="role-scope-model",
            request_type="chat",
            charge=charge,
            cost=1.0,
            charge_source="balance",
            status="success",
            latency_ms=100,
            is_stream=False,
            created_at=now_shanghai(),
        )
        db.add(usage)
        await db.flush()
        await create_api_usage_revenue_event(db, usage)

    payment = Payment(
        id=str(uuid.uuid4()),
        order_no="ROLE-SALES-001",
        user_id=sales_user.id,
        amount=50.0,
        payment_method="alipay",
        status="paid",
        paid_at=now_shanghai(),
    )
    db.add(payment)
    await db.flush()
    await create_sales_recharge_event(db, payment)

    request = SimpleNamespace(headers={}, url=SimpleNamespace(scheme="http", netloc="test"))
    owner_access = await build_distribution_access_context(db, owner)
    owner_sources = await list_sources(request=request, q=None, type=None, status=None, db=db, _=owner_access)
    assert [row["id"] for row in owner_sources] == [partner_a.id]
    owner_report = await partner_revenue_report(db=db, _=owner_access)
    assert {item["source_id"] for item in owner_report["items"]} == {partner_a.id}
    owner_cross_report = await partner_revenue_report(source_id=partner_b.id, db=db, _=owner_access)
    assert owner_cross_report["items"] == []

    admin_access = await build_distribution_access_context(db, channel_admin)
    admin_sources = await list_sources(request=request, q=None, type=None, status=None, db=db, _=admin_access)
    assert {row["id"] for row in admin_sources} == {partner_a.id, partner_b.id}

    sales_access = await build_distribution_access_context(db, sales_account)
    sales_sources = await list_sources(request=request, q=None, type=None, status=None, db=db, _=sales_access)
    assert [row["id"] for row in sales_sources] == [sales_source.id]
    sales_report = await sales_performance_report(db=db, _=sales_access)
    assert {item["source_id"] for item in sales_report["items"]} == {sales_source.id}
    with pytest.raises(HTTPException) as exc_info:
        await partner_revenue_report(db=db, _=sales_access)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_source_owner_auto_grants_scoped_distribution_access(db):
    from app.api.admin.distribution import DistributionSourceCreate, create_source, list_sources
    from app.core.distribution_access import (
        DISTRIBUTION_ROLE_CHANNEL_ADMIN,
        DISTRIBUTION_ROLE_CHANNEL_OWNER,
        DISTRIBUTION_ROLE_SALES_REP,
        build_distribution_access_context,
    )
    from app.models.distribution import DistributionSource, DistributionUserRole
    from fastapi import HTTPException
    from sqlalchemy import select

    admin = await _create_user(db, "admin", role="super_admin")
    sales_owner = await _create_user(db, "sales-owner", distribution_role=DISTRIBUTION_ROLE_SALES_REP)
    channel_owner = await _create_user(db, "partner-owner", distribution_role=DISTRIBUTION_ROLE_CHANNEL_OWNER)
    channel_admin = await _create_user(db, "partner-admin", distribution_role=DISTRIBUTION_ROLE_CHANNEL_ADMIN)
    request = SimpleNamespace(headers={}, url=SimpleNamespace(scheme="http", netloc="test"), client=None)

    created_sales = await create_source(
        DistributionSourceCreate(type="sales_rep", name="Sales Owner Source", owner_user_id=sales_owner.id),
        request=request,
        db=db,
        admin=admin,
    )
    created_partner = await create_source(
        DistributionSourceCreate(type="partner_channel", name="Partner Owner Source", owner_user_id=channel_owner.id),
        request=request,
        db=db,
        admin=admin,
    )
    await db.flush()

    sales_source = await db.scalar(select(DistributionSource).where(DistributionSource.id == created_sales["id"]))
    partner_source = await db.scalar(select(DistributionSource).where(DistributionSource.id == created_partner["id"]))
    assert sales_source.owner_user_id == sales_owner.id
    assert partner_source.owner_user_id == channel_owner.id
    assert await db.scalar(
        select(DistributionUserRole).where(
            DistributionUserRole.user_id == sales_owner.id,
            DistributionUserRole.role_code == DISTRIBUTION_ROLE_SALES_REP,
            DistributionUserRole.source_id == sales_source.id,
        )
    )
    assert await db.scalar(
        select(DistributionUserRole).where(
            DistributionUserRole.user_id == channel_owner.id,
            DistributionUserRole.role_code == DISTRIBUTION_ROLE_CHANNEL_OWNER,
            DistributionUserRole.source_id == partner_source.id,
        )
    )

    sales_access = await build_distribution_access_context(db, sales_owner)
    sales_sources = await list_sources(request=request, q=None, type=None, status=None, db=db, _=sales_access)
    assert [row["id"] for row in sales_sources] == [sales_source.id]

    partner_access = await build_distribution_access_context(db, channel_owner)
    partner_sources = await list_sources(request=request, q=None, type=None, status=None, db=db, _=partner_access)
    assert [row["id"] for row in partner_sources] == [partner_source.id]

    channel_admin_access = await build_distribution_access_context(db, channel_admin)
    channel_admin_sources = await list_sources(request=request, q=None, type="partner_channel", status=None, db=db, _=channel_admin_access)
    assert [row["id"] for row in channel_admin_sources] == [partner_source.id]

    with pytest.raises(HTTPException) as exc_info:
        await create_source(
            DistributionSourceCreate(type="partner_channel", name="Wrong Owner", owner_user_id=sales_owner.id),
            request=request,
            db=db,
            admin=admin,
        )
    assert exc_info.value.status_code == 400
    assert "渠道拥有者" in exc_info.value.detail


@pytest.mark.asyncio
async def test_sales_recharge_and_refund_events_are_idempotent(db):
    from app.core.distribution import (
        bind_user_to_ref_code,
        create_sales_recharge_event,
        create_sales_recharge_refund_event,
    )
    from app.config import now_shanghai
    from app.models.payment import Payment

    user = await _create_user(db)
    source, code = await _create_source(db, "sales_rep")
    await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="test")

    payment = Payment(
        id=str(uuid.uuid4()),
        order_no="OGTEST001",
        user_id=user.id,
        amount=100.0,
        payment_method="alipay",
        status="paid",
        paid_at=now_shanghai(),
    )
    db.add(payment)
    await db.flush()

    event = await create_sales_recharge_event(db, payment)
    duplicate = await create_sales_recharge_event(db, payment)
    assert duplicate.id == event.id
    assert event.source_id == source.id
    assert event.commissionable_amount == 100.0

    payment.status = "refunded"
    payment.refund_status = "success"
    payment.refund_amount = 100.0
    payment.refund_request_no = "RF001"
    refund = await create_sales_recharge_refund_event(db, payment)
    assert refund.event_type == "recharge_refund"
    assert refund.source_id == source.id
    assert refund.commissionable_amount == -100.0


@pytest.mark.asyncio
async def test_partner_usage_subscription_and_settlement(db):
    from app.config import now_shanghai
    from app.core.distribution import (
        add_non_commissionable_credit,
        bind_user_to_ref_code,
        create_api_usage_revenue_event,
        create_subscription_revenue_event,
        generate_partner_settlement,
    )
    from app.models.subscription import SubscriptionOrder, SubscriptionPlan
    from app.models.published_model import PublishedModel
    from app.models.usage import UsageLog

    user = await _create_user(db)
    source, code = await _create_source(db, "partner_channel", rate=0.2)
    await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="test")
    await add_non_commissionable_credit(db, user_id=user.id, amount=5.0, source_type="experience_gift", source_id="gift-1")

    db.add(PublishedModel(
        id=str(uuid.uuid4()),
        model_id="gpt-4o",
        display_name="gpt-4o",
        category="chat",
        pricing_mode="tokens",
        input_price=1.0,
        output_price=1.0,
        distribution_commission_cap_rate=0.2,
        is_published=True,
    ))
    await db.flush()

    usage = UsageLog(
        id=str(uuid.uuid4()),
        request_id="req-1",
        api_key_id="key-1",
        user_id=user.id,
        model="gpt-4o",
        upstream_model="gpt-4o",
        request_type="chat",
        charge=8.0,
        cost=1.0,
        charge_source="balance",
        status="success",
        latency_ms=100,
        is_stream=False,
        created_at=now_shanghai(),
    )
    db.add(usage)
    await db.flush()
    usage_event = await create_api_usage_revenue_event(db, usage)
    assert usage_event.excluded_amount == 5.0
    assert usage_event.commissionable_amount == 3.0
    assert usage_event.source_commission_rate_snapshot == 0.0
    assert usage_event.model_commission_cap_rate_snapshot == 0.2
    assert usage_event.commission_amount_snapshot == 0.6

    plan = SubscriptionPlan(
        id="plan-1",
        name="专业版套餐",
        price=10.0,
        billing_cycle="monthly",
    )
    db.add(plan)
    await db.flush()

    order = SubscriptionOrder(
        id=str(uuid.uuid4()),
        order_no="SUB-TEST",
        user_id=user.id,
        plan_id="plan-1",
        amount=10.0,
        status="paid",
        payment_method="balance",
        paid_at=now_shanghai(),
    )
    db.add(order)
    await db.flush()
    sub_event = await create_subscription_revenue_event(db, order, deduct_non_commissionable=True)
    assert sub_event.commissionable_amount == 10.0
    assert sub_event.commission_amount_snapshot == 0.0

    from app.api.admin.distribution import delete_settlement, partner_revenue_report, void_settlement
    from fastapi import HTTPException

    report = await partner_revenue_report(db=db, _=user)
    details_by_type = {item["event_type"]: item["event_detail"] for item in report["items"]}
    assert details_by_type["api_usage"]["model_name"] == "gpt-4o"
    assert details_by_type["subscription"]["plan_name"] == "专业版套餐"
    user_filtered_report = await partner_revenue_report(user_q=user.email, db=db, _=user)
    assert len(user_filtered_report["items"]) == 2
    missing_user_report = await partner_revenue_report(user_q="missing-user@example.com", db=db, _=user)
    assert missing_user_report["items"] == []
    assert missing_user_report["summary"] == []

    period = now_shanghai().strftime("%Y-%m")
    settlement = await generate_partner_settlement(db, source_id=source.id, period=period, operator="admin")
    assert settlement.revenue_amount == 13.0
    assert settlement.commission_amount == 0.6
    assert settlement.commission_rate == pytest.approx(0.046154)
    from app.models.distribution import DistributionRevenueEvent, DistributionSettlement, DistributionSettlementLine
    from sqlalchemy import func, select

    line_count = await db.scalar(
        select(func.count(DistributionSettlementLine.id)).where(DistributionSettlementLine.settlement_id == settlement.id)
    )
    assert line_count == 2

    settlement_id = settlement.id
    with pytest.raises(HTTPException) as exc_info:
        await delete_settlement(settlement_id, db=db, _=user)
    assert exc_info.value.status_code == 400

    await void_settlement(settlement_id, db=db, _=user)
    locked_event_count = await db.scalar(
        select(func.count(DistributionRevenueEvent.id)).where(DistributionRevenueEvent.settlement_id == settlement_id)
    )
    assert locked_event_count == 0

    await delete_settlement(settlement_id, db=db, _=user)
    await db.flush()
    assert await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id)) is None
    line_count = await db.scalar(
        select(func.count(DistributionSettlementLine.id)).where(DistributionSettlementLine.settlement_id == settlement_id)
    )
    assert line_count == 0


@pytest.mark.asyncio
async def test_mark_paid_requires_voucher_invoice_and_rejects_duplicate(db):
    from app.api.admin.distribution import SettlementPaidRequest, mark_settlement_paid
    from fastapi import HTTPException

    admin = await _create_user(db, "pay-admin", role="super_admin")
    source, _ = await _create_source(db, "partner_channel", name="Invoice Partner")
    source.invoice_required = True
    settlement = await _create_settlement(db, source, amount=120.0)

    request = SettlementPaidRequest(
        tax_withholding_amount=0.0,
        actual_paid_amount=120.0,
        payment_method="bank_transfer",
        payment_reference_no="BANK-001",
        invoice_status="received",
    )
    with pytest.raises(HTTPException) as exc_info:
        await mark_settlement_paid(settlement.id, request, db=db, admin=admin)
    assert exc_info.value.status_code == 400
    assert "付款凭证" in exc_info.value.detail

    await _add_attachment(db, settlement, "payment_voucher", "voucher.pdf")
    with pytest.raises(HTTPException) as exc_info:
        await mark_settlement_paid(settlement.id, request, db=db, admin=admin)
    assert exc_info.value.status_code == 400
    assert "发票" in exc_info.value.detail

    await _add_attachment(db, settlement, "invoice", "invoice.pdf")
    with pytest.raises(HTTPException) as exc_info:
        await mark_settlement_paid(
            settlement.id,
            SettlementPaidRequest(
                tax_withholding_amount=0.0,
                actual_paid_amount=120.0,
                payment_method="bank_transfer",
                payment_reference_no="BANK-001",
                invoice_status="pending",
            ),
            db=db,
            admin=admin,
        )
    assert exc_info.value.status_code == 400
    assert "已收票" in exc_info.value.detail

    await mark_settlement_paid(settlement.id, request, db=db, admin=admin)
    assert settlement.status == "paid"
    assert settlement.payment_reference_no == "BANK-001"
    assert settlement.actual_paid_amount == 120.0

    with pytest.raises(HTTPException) as exc_info:
        await mark_settlement_paid(settlement.id, request, db=db, admin=admin)
    assert exc_info.value.status_code == 400
    assert "已确认" in exc_info.value.detail


@pytest.mark.asyncio
async def test_mark_paid_rejects_below_minimum_and_invalid_actual_amount(db):
    from app.api.admin.distribution import SettlementPaidRequest, mark_settlement_paid
    from fastapi import HTTPException

    admin = await _create_user(db, "pay-admin-2", role="super_admin")
    source, _ = await _create_source(db, "partner_channel", name="Small Partner")
    small = await _create_settlement(db, source, period="2026-05", amount=80.0)
    await _add_attachment(db, small, "payment_voucher", "voucher-small.pdf")
    with pytest.raises(HTTPException) as exc_info:
        await mark_settlement_paid(
            small.id,
            SettlementPaidRequest(
                tax_withholding_amount=0,
                actual_paid_amount=80,
                payment_method="bank_transfer",
                payment_reference_no="BANK-SMALL",
            ),
            db=db,
            admin=admin,
        )
    assert exc_info.value.status_code == 400
    assert "低于" in exc_info.value.detail

    normal = await _create_settlement(db, source, period="2026-06", amount=120.0)
    await _add_attachment(db, normal, "payment_voucher", "voucher-normal.pdf")
    with pytest.raises(HTTPException) as exc_info:
        await mark_settlement_paid(
            normal.id,
            SettlementPaidRequest(
                tax_withholding_amount=20,
                actual_paid_amount=120,
                payment_method="bank_transfer",
                payment_reference_no="BANK-BAD",
            ),
            db=db,
            admin=admin,
        )
    assert exc_info.value.status_code == 400
    assert "实付金额" in exc_info.value.detail


@pytest.mark.asyncio
async def test_settlement_attachment_upload_delete_and_paid_lock(db, tmp_path, monkeypatch):
    from io import BytesIO
    from pathlib import Path

    from app.api.admin import distribution as distribution_api
    from app.models.distribution import DistributionSettlementAttachment
    from fastapi import HTTPException, UploadFile
    from sqlalchemy import select
    from starlette.datastructures import Headers

    admin = await _create_user(db, "attachment-admin", role="super_admin")
    source, _ = await _create_source(db, "partner_channel", name="Attachment Partner")
    settlement = await _create_settlement(db, source, amount=120.0)
    monkeypatch.setattr(distribution_api, "ATTACHMENT_ROOT", tmp_path)

    upload = UploadFile(
        filename="voucher.pdf",
        file=BytesIO(b"%PDF-1.4 voucher"),
        headers=Headers({"content-type": "application/pdf"}),
    )
    result = await distribution_api.upload_settlement_attachment(
        settlement.id,
        attachment_type="payment_voucher",
        remark="bank slip",
        file=upload,
        db=db,
        admin=admin,
    )
    attachment_id = result["attachment"]["id"]
    attachment = await db.scalar(select(DistributionSettlementAttachment).where(DistributionSettlementAttachment.id == attachment_id))
    assert attachment.file_name == "voucher.pdf"
    assert attachment.remark == "bank slip"
    assert Path(attachment.storage_path).exists()

    await distribution_api.delete_settlement_attachment(settlement.id, attachment_id, db=db, admin=admin)
    await db.flush()
    assert await db.scalar(select(DistributionSettlementAttachment).where(DistributionSettlementAttachment.id == attachment_id)) is None
    assert not Path(attachment.storage_path).exists()

    settlement.status = "paid"
    await db.flush()
    paid_upload = UploadFile(
        filename="paid-voucher.pdf",
        file=BytesIO(b"%PDF-1.4 paid"),
        headers=Headers({"content-type": "application/pdf"}),
    )
    with pytest.raises(HTTPException) as exc_info:
        await distribution_api.upload_settlement_attachment(
            settlement.id,
            attachment_type="payment_voucher",
            file=paid_upload,
            db=db,
            admin=admin,
        )
    assert exc_info.value.status_code == 400
    assert "已付款" in exc_info.value.detail


@pytest.mark.asyncio
async def test_deferred_settlement_carries_once_and_void_releases_link(db):
    from app.api.admin.distribution import defer_settlement, void_settlement
    from app.config import now_shanghai
    from app.core.distribution import generate_partner_settlement
    from app.models.distribution import DistributionRevenueEvent

    admin = await _create_user(db, "defer-admin", role="super_admin")
    source, _ = await _create_source(db, "partner_channel", name="Carry Partner")
    deferred = await _create_settlement(db, source, period="2026-05", amount=80.0)

    await defer_settlement(deferred.id, db=db, admin=admin)
    assert deferred.status == "deferred"
    assert deferred.carry_out_amount == 80.0

    event = DistributionRevenueEvent(
        id=str(uuid.uuid4()),
        source_id=source.id,
        user_id=admin.id,
        event_type="api_usage",
        business_table="usage_logs",
        business_id="carry-usage-1",
        reference_no="carry-usage-1",
        gross_amount=200.0,
        excluded_amount=0.0,
        commissionable_amount=200.0,
        source_type_snapshot="partner_channel",
        commission_rate_snapshot=0.2,
        commission_amount_snapshot=40.0,
        occurred_at=now_shanghai().replace(year=2026, month=6, day=10),
    )
    db.add(event)
    await db.flush()

    next_settlement = await generate_partner_settlement(db, source_id=source.id, period="2026-06", operator="admin")
    assert next_settlement.carry_in_amount == 80.0
    assert next_settlement.payable_amount == 120.0
    assert deferred.carried_to_settlement_id == next_settlement.id

    await void_settlement(next_settlement.id, db=db, _=admin)
    assert deferred.carried_to_settlement_id is None


@pytest.mark.asyncio
async def test_source_payout_identity_is_masked_for_channel_owner(db):
    from app.api.admin.distribution import DistributionSourceCreate, create_source, list_sources
    from app.core.distribution_access import DISTRIBUTION_ROLE_CHANNEL_OWNER, build_distribution_access_context

    admin = await _create_user(db, "payout-admin", role="super_admin")
    owner = await _create_user(db, "payout-owner", distribution_role=DISTRIBUTION_ROLE_CHANNEL_OWNER)
    request = SimpleNamespace(headers={}, url=SimpleNamespace(scheme="http", netloc="test"), client=None)
    created = await create_source(
        DistributionSourceCreate(
            type="partner_channel",
            name="Personal Partner",
            owner_user_id=owner.id,
            payout_recipient_type="individual",
            payout_recipient_name="张三",
            payout_account_type="bank",
            payout_bank_name="招商银行",
            payout_account_no="6225888888888888",
            payout_identity_type="id_card",
            payout_identity_no="110101199001011234",
            payout_identity_verified=True,
        ),
        request=request,
        db=db,
        admin=admin,
    )
    assert created["payout_account_no"] == "6225888888888888"
    assert created["payout_identity_no"] == "110101199001011234"

    access = await build_distribution_access_context(db, owner)
    rows = await list_sources(request=request, q=None, type="partner_channel", status=None, db=db, _=access)
    assert len(rows) == 1
    assert rows[0]["payout_account_no"] is None
    assert rows[0]["payout_identity_no"] is None
    assert rows[0]["payout_account_no_masked"].startswith("6225")
    assert rows[0]["payout_identity_no_masked"].endswith("1234")


@pytest.mark.asyncio
async def test_partner_usage_commission_uses_model_rate_after_gift_deduction(db):
    from app.config import now_shanghai
    from app.core.distribution import add_non_commissionable_credit, bind_user_to_ref_code, create_api_usage_revenue_event
    from app.models.published_model import PublishedModel
    from app.models.usage import UsageLog

    user = await _create_user(db, user_id="partner-gift-user")
    source, code = await _create_source(db, "partner_channel", rate=0.2)
    await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="test")
    await add_non_commissionable_credit(db, user_id=user.id, amount=0.47, source_type="experience_gift", source_id="gift-video")

    db.add(PublishedModel(
        id=str(uuid.uuid4()),
        model_id="wan2.6-t2v",
        display_name="wan2.6-t2v",
        category="video",
        pricing_mode="second",
        cost_per_second=0.474,
        sale_per_second=0.6,
        distribution_commission_cap_rate=0.05,
        is_published=True,
    ))
    await db.flush()

    usage = UsageLog(
        id=str(uuid.uuid4()),
        request_id="req-video-after-gift",
        api_key_id="key-1",
        user_id=user.id,
        model="wan2.6-t2v",
        upstream_model="wan2.6-t2v",
        request_type="video",
        charge=3.0,
        cost=2.37,
        charge_source="balance",
        status="success",
        latency_ms=100,
        is_stream=False,
        created_at=now_shanghai(),
    )
    db.add(usage)
    await db.flush()

    event = await create_api_usage_revenue_event(db, usage)
    assert event.source_commission_rate_snapshot == 0.0
    assert event.excluded_amount == pytest.approx(0.47)
    assert event.commissionable_amount == pytest.approx(2.53)
    assert event.model_commission_cap_rate_snapshot == 0.05
    assert event.runtime_margin_rate_snapshot == pytest.approx(round((2.53 - 2.37) / 2.53, 6))
    assert event.commission_rate_snapshot == pytest.approx(0.05)
    assert event.commission_amount_snapshot == pytest.approx(0.1265)


@pytest.mark.asyncio
async def test_partner_usage_commission_is_capped_by_event_break_even_rate(db):
    from app.config import now_shanghai
    from app.core.distribution import add_non_commissionable_credit, bind_user_to_ref_code, create_api_usage_revenue_event
    from app.models.published_model import PublishedModel
    from app.models.usage import UsageLog

    user = await _create_user(db, user_id="partner-break-even-user")
    source, code = await _create_source(db, "partner_channel", rate=0.2)
    await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="test")
    await add_non_commissionable_credit(db, user_id=user.id, amount=0.47, source_type="experience_gift", source_id="gift-video-cap")

    db.add(PublishedModel(
        id=str(uuid.uuid4()),
        model_id="risk-video-model",
        display_name="risk-video-model",
        category="video",
        pricing_mode="second",
        cost_per_second=0.474,
        sale_per_second=0.6,
        distribution_commission_cap_rate=0.21,
        is_published=True,
    ))
    await db.flush()

    usage = UsageLog(
        id=str(uuid.uuid4()),
        request_id="req-video-break-even",
        api_key_id="key-1",
        user_id=user.id,
        model="risk-video-model",
        upstream_model="risk-video-model",
        request_type="video",
        charge=3.0,
        cost=2.37,
        charge_source="balance",
        status="success",
        latency_ms=100,
        is_stream=False,
        created_at=now_shanghai(),
    )
    db.add(usage)
    await db.flush()

    event = await create_api_usage_revenue_event(db, usage)
    break_even_rate = (2.53 - 2.37) / 2.53
    assert event.model_commission_cap_rate_snapshot == 0.21
    assert event.runtime_margin_rate_snapshot == pytest.approx(round(break_even_rate, 6))
    assert event.commission_rate_snapshot == pytest.approx(round(break_even_rate, 6))
    assert event.commission_amount_snapshot == pytest.approx(0.16)


@pytest.mark.asyncio
async def test_partner_report_shows_model_rate_and_event_credit_balance(db):
    from app.config import now_shanghai
    from app.core.distribution import (
        add_non_commissionable_credit,
        bind_user_to_ref_code,
        create_api_usage_revenue_event,
    )
    from app.api.admin.distribution import partner_revenue_report
    from app.models.published_model import PublishedModel
    from app.models.usage import UsageLog

    user = await _create_user(db, user_id="partner-report-user")
    source, code = await _create_source(db, "partner_channel", rate=0.2)
    await bind_user_to_ref_code(db, user_id=user.id, ref_code=code.ref_code, operator="test")
    await add_non_commissionable_credit(db, user_id=user.id, amount=5.0, source_type="experience_gift", source_id="gift-report")

    db.add(PublishedModel(
        id=str(uuid.uuid4()),
        model_id="wan2.6-t2i",
        display_name="wan2.6-t2i",
        category="image",
        distribution_commission_cap_rate=0.05,
        is_published=True,
    ))
    await db.flush()

    base_time = now_shanghai()
    usage_rows = [
        ("req-wan", "wan2.6-t2i", 0.2, 0.158, base_time),
        ("req-missing", "missing-model", 0.26, 0.1, base_time + timedelta(minutes=1)),
    ]
    for request_id, model, charge, cost, created_at in usage_rows:
        usage = UsageLog(
            id=str(uuid.uuid4()),
            request_id=request_id,
            api_key_id="key-1",
            user_id=user.id,
            model=model,
            upstream_model=model,
            request_type="image",
            charge=charge,
            cost=cost,
            charge_source="balance",
            status="success",
            latency_ms=100,
            is_stream=False,
            created_at=created_at,
        )
        db.add(usage)
        await db.flush()
        await create_api_usage_revenue_event(db, usage)

    report = await partner_revenue_report(db=db, _=user)
    by_ref = {item["reference_no"]: item for item in report["items"]}
    assert by_ref["req-wan"]["model_commission_cap_rate"] == pytest.approx(0.05)
    assert by_ref["req-wan"]["model_commission_configured"] is True
    assert by_ref["req-wan"]["commission_rate"] == 0.0
    assert by_ref["req-wan"]["non_commissionable_credit_remaining_after"] == pytest.approx(4.8)
    assert by_ref["req-missing"]["model_commission_cap_rate"] is None
    assert by_ref["req-missing"]["model_commission_configured"] is False
    assert by_ref["req-missing"]["non_commissionable_credit_remaining_after"] == pytest.approx(4.54)
