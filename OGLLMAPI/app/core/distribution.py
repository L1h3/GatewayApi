from __future__ import annotations

import random
import string
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.models.distribution import (
    DistributionCode,
    DistributionRevenueEvent,
    DistributionSettlement,
    DistributionSettlementLine,
    DistributionSource,
    UserAttribution,
    UserAttributionHistory,
    UserNonCommissionableCredit,
)
from app.models.payment import Payment
from app.models.published_model import PublishedModel
from app.models.subscription import SubscriptionOrder
from app.models.usage import UsageLog


SOURCE_TYPE_SALES = "sales_rep"
SOURCE_TYPE_PARTNER = "partner_channel"
ACTIVE = "active"
REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@dataclass
class AttributionSnapshot:
    source: DistributionSource
    code_id: str | None


def normalize_ref_code(ref_code: str | None) -> str:
    return (ref_code or "").strip().upper()


def _source_prefix(source_type: str) -> str:
    if source_type == SOURCE_TYPE_SALES:
        return "S"
    if source_type == SOURCE_TYPE_PARTNER:
        return "P"
    raise ValueError("unsupported distribution source type")


async def generate_ref_code(db: AsyncSession, source_type: str) -> str:
    """生成全局唯一推广码。数据库唯一约束是最终保障。"""

    prefix = _source_prefix(source_type)
    for _ in range(20):
        suffix = "".join(random.choice(REF_ALPHABET) for _ in range(6))
        ref_code = f"{prefix}-{suffix}"
        exists = await db.scalar(select(func.count(DistributionCode.id)).where(DistributionCode.ref_code == ref_code))
        if not exists:
            return ref_code
    raise RuntimeError("failed to generate unique ref_code")


async def resolve_active_ref_code(
    db: AsyncSession,
    ref_code: str | None,
    *,
    touch_last_used: bool = False,
) -> tuple[DistributionSource, DistributionCode] | None:
    code_value = normalize_ref_code(ref_code)
    if not code_value:
        return None
    result = await db.execute(
        select(DistributionSource, DistributionCode)
        .join(DistributionCode, DistributionCode.source_id == DistributionSource.id)
        .where(
            DistributionCode.ref_code == code_value,
            DistributionCode.status == ACTIVE,
            DistributionSource.status == ACTIVE,
        )
    )
    row = result.first()
    if not row:
        return None
    source, code = row
    if touch_last_used:
        code.last_used_at = now_shanghai()
        await db.flush()
    return source, code


async def get_user_attribution_snapshot(db: AsyncSession, user_id: str) -> AttributionSnapshot | None:
    result = await db.execute(
        select(UserAttribution, DistributionSource)
        .join(DistributionSource, DistributionSource.id == UserAttribution.current_source_id)
        .where(UserAttribution.user_id == user_id)
    )
    row = result.first()
    if not row:
        return None
    attribution, source = row
    return AttributionSnapshot(source=source, code_id=attribution.current_code_id)


async def bind_user_to_ref_code(
    db: AsyncSession,
    *,
    user_id: str,
    ref_code: str | None,
    operator: str = "system",
    reason: str | None = None,
    bind_type: str = "auto_register",
) -> UserAttribution | None:
    resolved = await resolve_active_ref_code(db, ref_code, touch_last_used=True)
    if not resolved:
        return None
    source, code = resolved
    now = now_shanghai()
    existing = await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user_id))
    if existing:
        return existing

    attribution = UserAttribution(
        id=str(uuid.uuid4()),
        user_id=user_id,
        current_source_id=source.id,
        current_code_id=code.id,
        first_source_id=source.id,
        first_code_id=code.id,
        bound_at=now,
        current_effective_from=now,
        bind_type=bind_type,
        remark=reason,
        updated_by=operator,
        updated_at=now,
    )
    history = UserAttributionHistory(
        id=str(uuid.uuid4()),
        user_id=user_id,
        old_source_id=None,
        old_code_id=None,
        new_source_id=source.id,
        new_code_id=code.id,
        change_type=bind_type,
        effective_from=now,
        operator=operator,
        reason=reason or "用户通过推广链接注册并自动归因",
        created_at=now,
    )
    db.add(attribution)
    db.add(history)
    await db.flush()
    return attribution


async def manual_set_user_attribution(
    db: AsyncSession,
    *,
    user_id: str,
    source_id: str,
    operator: str,
    reason: str,
    code_id: str | None = None,
) -> UserAttribution:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("reason is required")
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise ValueError("distribution source not found")
    if source.status != ACTIVE:
        raise ValueError("distribution source is inactive")

    if code_id:
        code = await db.scalar(
            select(DistributionCode).where(
                DistributionCode.id == code_id,
                DistributionCode.source_id == source_id,
                DistributionCode.status == ACTIVE,
            )
        )
    else:
        code = await db.scalar(
            select(DistributionCode)
            .where(
                DistributionCode.source_id == source_id,
                DistributionCode.status == ACTIVE,
            )
            .order_by(DistributionCode.created_at.asc())
            .limit(1)
        )
    if not code:
        raise ValueError("active ref_code not found")

    now = now_shanghai()
    attribution = await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user_id).with_for_update())
    if attribution:
        change_type = "manual_rebind"
        old_source_id = attribution.current_source_id
        old_code_id = attribution.current_code_id
        attribution.current_source_id = source.id
        attribution.current_code_id = code.id
        attribution.current_effective_from = now
        attribution.bind_type = change_type
        attribution.remark = reason
        attribution.updated_by = operator
        attribution.updated_at = now
    else:
        change_type = "manual_bind"
        old_source_id = None
        old_code_id = None
        attribution = UserAttribution(
            id=str(uuid.uuid4()),
            user_id=user_id,
            current_source_id=source.id,
            current_code_id=code.id,
            first_source_id=source.id,
            first_code_id=code.id,
            bound_at=now,
            current_effective_from=now,
            bind_type=change_type,
            remark=reason,
            updated_by=operator,
            updated_at=now,
        )
        db.add(attribution)

    db.add(
        UserAttributionHistory(
            id=str(uuid.uuid4()),
            user_id=user_id,
            old_source_id=old_source_id,
            old_code_id=old_code_id,
            new_source_id=source.id,
            new_code_id=code.id,
            change_type=change_type,
            effective_from=now,
            operator=operator,
            reason=reason,
            created_at=now,
        )
    )
    await db.flush()
    return attribution


async def manual_delete_user_attribution(
    db: AsyncSession,
    *,
    user_id: str,
    operator: str,
    reason: str,
) -> UserAttribution:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("reason is required")

    attribution = await db.scalar(select(UserAttribution).where(UserAttribution.user_id == user_id).with_for_update())
    if not attribution:
        raise ValueError("user attribution not found")

    now = now_shanghai()
    old_source_id = attribution.current_source_id
    old_code_id = attribution.current_code_id
    db.add(
        UserAttributionHistory(
            id=str(uuid.uuid4()),
            user_id=user_id,
            old_source_id=old_source_id,
            old_code_id=old_code_id,
            new_source_id=old_source_id,
            new_code_id=None,
            change_type="manual_unbind",
            effective_from=now,
            operator=operator,
            reason=reason,
            created_at=now,
        )
    )
    await db.delete(attribution)
    await db.flush()
    return attribution


async def add_non_commissionable_credit(
    db: AsyncSession,
    *,
    user_id: str | None,
    amount: float,
    source_type: str,
    source_id: str | None = None,
) -> UserNonCommissionableCredit | None:
    if not user_id or amount <= 0:
        return None
    if source_id:
        existing = await db.scalar(
            select(UserNonCommissionableCredit).where(
                UserNonCommissionableCredit.user_id == user_id,
                UserNonCommissionableCredit.source_type == source_type,
                UserNonCommissionableCredit.source_id == source_id,
            )
        )
        if existing:
            return existing
    credit = UserNonCommissionableCredit(
        id=str(uuid.uuid4()),
        user_id=user_id,
        amount_total=round(float(amount), 6),
        amount_remaining=round(float(amount), 6),
        source_type=source_type,
        source_id=source_id,
        created_at=now_shanghai(),
    )
    db.add(credit)
    await db.flush()
    return credit


async def consume_non_commissionable_credit(db: AsyncSession, user_id: str, amount: float) -> float:
    """按创建时间 FIFO 扣减不可分成额度，返回本次排除金额。"""

    remaining_charge = round(float(amount or 0.0), 6)
    if remaining_charge <= 0:
        return 0.0
    excluded = 0.0
    result = await db.execute(
        select(UserNonCommissionableCredit)
        .where(
            UserNonCommissionableCredit.user_id == user_id,
            UserNonCommissionableCredit.amount_remaining > 0,
        )
        .order_by(UserNonCommissionableCredit.created_at.asc(), UserNonCommissionableCredit.id.asc())
        .with_for_update()
    )
    for credit in result.scalars().all():
        if remaining_charge <= 0:
            break
        take = min(float(credit.amount_remaining or 0.0), remaining_charge)
        credit.amount_remaining = round(float(credit.amount_remaining or 0.0) - take, 6)
        remaining_charge = round(remaining_charge - take, 6)
        excluded = round(excluded + take, 6)
    await db.flush()
    return excluded


async def _create_revenue_event(
    db: AsyncSession,
    *,
    source: DistributionSource,
    code_id: str | None,
    user_id: str,
    event_type: str,
    business_table: str,
    business_id: str,
    reference_no: str | None,
    gross_amount: float,
    excluded_amount: float,
    commissionable_amount: float,
    commission_rate: float | None = None,
    source_commission_rate: float | None = None,
    model_commission_cap_rate: float | None = None,
    runtime_margin_rate: float | None = None,
    occurred_at: datetime | None = None,
) -> DistributionRevenueEvent | None:
    existing = await db.scalar(
        select(DistributionRevenueEvent).where(
            DistributionRevenueEvent.business_table == business_table,
            DistributionRevenueEvent.business_id == business_id,
            DistributionRevenueEvent.event_type == event_type,
        )
    )
    if existing:
        return existing

    source_rate = 0.0
    rate = source_rate if commission_rate is None else float(commission_rate or 0.0)
    model_rate_snapshot = None if model_commission_cap_rate is None else round(float(model_commission_cap_rate or 0.0), 6)
    runtime_rate_snapshot = None if runtime_margin_rate is None else round(float(runtime_margin_rate or 0.0), 6)
    event = DistributionRevenueEvent(
        id=str(uuid.uuid4()),
        source_id=source.id,
        code_id=code_id,
        user_id=user_id,
        event_type=event_type,
        business_table=business_table,
        business_id=business_id,
        reference_no=reference_no,
        gross_amount=round(float(gross_amount or 0.0), 6),
        excluded_amount=round(float(excluded_amount or 0.0), 6),
        commissionable_amount=round(float(commissionable_amount or 0.0), 6),
        source_type_snapshot=source.type,
        source_commission_rate_snapshot=round(float(source_commission_rate if source_commission_rate is not None else source_rate), 6),
        model_commission_cap_rate_snapshot=model_rate_snapshot,
        runtime_margin_rate_snapshot=runtime_rate_snapshot,
        commission_rate_snapshot=round(rate, 6),
        commission_amount_snapshot=round(float(commissionable_amount or 0.0) * rate, 6),
        occurred_at=occurred_at or now_shanghai(),
        status=ACTIVE,
        created_at=now_shanghai(),
    )
    db.add(event)
    await db.flush()
    return event


async def _api_usage_commission_rates(
    db: AsyncSession,
    source: DistributionSource,
    usage_log: UsageLog,
    commissionable_amount: float,
) -> dict:
    source_rate = 0.0
    model_cap_rate: float | None = None
    published_model = await db.scalar(select(PublishedModel).where(PublishedModel.model_id == usage_log.model))
    if published_model and published_model.distribution_commission_cap_rate is not None:
        model_cap_rate = max(0.0, min(1.0, float(published_model.distribution_commission_cap_rate or 0.0)))

    commissionable = float(commissionable_amount or 0.0)
    if commissionable <= 0:
        runtime_margin_rate = 0.0
        effective_rate = 0.0
    else:
        # 赠送额度扣掉后，成本仍按整次调用发生；最终比例不能超过本次保本上限。
        cost = max(0.0, float(usage_log.cost or 0.0))
        runtime_margin_rate = max(0.0, min(1.0, (commissionable - cost) / commissionable))
        effective_rate = min(model_cap_rate, runtime_margin_rate) if model_cap_rate is not None else 0.0
    return {
        "commission_rate": round(effective_rate, 6),
        "source_commission_rate": round(source_rate, 6),
        "model_commission_cap_rate": None if model_cap_rate is None else round(model_cap_rate, 6),
        "runtime_margin_rate": round(runtime_margin_rate, 6),
    }


async def create_sales_recharge_event(db: AsyncSession, payment: Payment) -> DistributionRevenueEvent | None:
    snapshot = await get_user_attribution_snapshot(db, payment.user_id)
    if not snapshot or snapshot.source.type != SOURCE_TYPE_SALES:
        return None
    return await _create_revenue_event(
        db,
        source=snapshot.source,
        code_id=snapshot.code_id,
        user_id=payment.user_id,
        event_type="recharge",
        business_table="payments",
        business_id=payment.id,
        reference_no=payment.order_no,
        gross_amount=payment.amount,
        excluded_amount=0.0,
        commissionable_amount=payment.amount,
        occurred_at=payment.paid_at or now_shanghai(),
    )


async def create_sales_recharge_refund_event(db: AsyncSession, payment: Payment) -> DistributionRevenueEvent | None:
    original = await db.scalar(
        select(DistributionRevenueEvent).where(
            DistributionRevenueEvent.business_table == "payments",
            DistributionRevenueEvent.business_id == payment.id,
            DistributionRevenueEvent.event_type == "recharge",
        )
    )
    if original:
        source = await db.scalar(select(DistributionSource).where(DistributionSource.id == original.source_id))
        if not source:
            return None
        code_id = original.code_id
    else:
        snapshot = await get_user_attribution_snapshot(db, payment.user_id)
        if not snapshot or snapshot.source.type != SOURCE_TYPE_SALES:
            return None
        source = snapshot.source
        code_id = snapshot.code_id
    refund_amount = float(payment.refund_amount or payment.amount or 0.0)
    return await _create_revenue_event(
        db,
        source=source,
        code_id=code_id,
        user_id=payment.user_id,
        event_type="recharge_refund",
        business_table="payments",
        business_id=payment.id,
        reference_no=payment.refund_request_no or payment.order_no,
        gross_amount=-refund_amount,
        excluded_amount=0.0,
        commissionable_amount=-refund_amount,
        occurred_at=payment.refunded_at or now_shanghai(),
    )


async def create_api_usage_revenue_event(db: AsyncSession, usage_log: UsageLog) -> DistributionRevenueEvent | None:
    if usage_log.status != "success":
        return None
    charge = float(usage_log.charge or 0.0)
    if charge <= 0:
        return None
    if (usage_log.charge_source or "balance") in {"free", "subscription"}:
        return None

    snapshot = await get_user_attribution_snapshot(db, usage_log.user_id)
    if not snapshot or snapshot.source.type != SOURCE_TYPE_PARTNER:
        return None

    excluded = await consume_non_commissionable_credit(db, usage_log.user_id, charge)
    commissionable = max(0.0, round(charge - excluded, 6))
    commission_rates = await _api_usage_commission_rates(db, snapshot.source, usage_log, commissionable)
    return await _create_revenue_event(
        db,
        source=snapshot.source,
        code_id=snapshot.code_id,
        user_id=usage_log.user_id,
        event_type="api_usage",
        business_table="usage_logs",
        business_id=usage_log.id,
        reference_no=usage_log.request_id,
        gross_amount=charge,
        excluded_amount=excluded,
        commissionable_amount=commissionable,
        **commission_rates,
        occurred_at=usage_log.created_at,
    )


async def create_subscription_revenue_event(
    db: AsyncSession,
    order: SubscriptionOrder,
    *,
    deduct_non_commissionable: bool,
) -> DistributionRevenueEvent | None:
    if order.status != "paid":
        return None
    amount = float(order.amount or 0.0)
    if amount <= 0:
        return None
    snapshot = await get_user_attribution_snapshot(db, order.user_id)
    if not snapshot or snapshot.source.type != SOURCE_TYPE_PARTNER:
        return None
    excluded = await consume_non_commissionable_credit(db, order.user_id, amount) if deduct_non_commissionable else 0.0
    commissionable = max(0.0, round(amount - excluded, 6))
    return await _create_revenue_event(
        db,
        source=snapshot.source,
        code_id=snapshot.code_id,
        user_id=order.user_id,
        event_type="subscription",
        business_table="subscription_orders",
        business_id=order.id,
        reference_no=order.order_no,
        gross_amount=amount,
        excluded_amount=excluded,
        commissionable_amount=commissionable,
        occurred_at=order.paid_at or now_shanghai(),
    )


async def create_subscription_refund_event(db: AsyncSession, order: SubscriptionOrder) -> DistributionRevenueEvent | None:
    original = await db.scalar(
        select(DistributionRevenueEvent).where(
            DistributionRevenueEvent.business_table == "subscription_orders",
            DistributionRevenueEvent.business_id == order.id,
            DistributionRevenueEvent.event_type == "subscription",
        )
    )
    if not original:
        return None
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == original.source_id))
    if not source:
        return None
    amount = abs(float(original.commissionable_amount or order.amount or 0.0))
    return await _create_revenue_event(
        db,
        source=source,
        code_id=original.code_id,
        user_id=order.user_id,
        event_type="subscription_refund",
        business_table="subscription_orders",
        business_id=order.id,
        reference_no=order.order_no,
        gross_amount=-float(order.amount or 0.0),
        excluded_amount=0.0,
        commissionable_amount=-amount,
        occurred_at=now_shanghai(),
    )


def period_bounds(period: str) -> tuple[datetime, datetime]:
    try:
        start = datetime.strptime(period, "%Y-%m")
    except ValueError as exc:
        raise ValueError("period must be YYYY-MM") from exc
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


async def generate_partner_settlement(
    db: AsyncSession,
    *,
    source_id: str,
    period: str,
    operator: str,
    remark: str | None = None,
) -> DistributionSettlement:
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source or source.type != SOURCE_TYPE_PARTNER:
        raise ValueError("partner channel not found")
    start, end = period_bounds(period)

    existing = await db.scalar(
        select(DistributionSettlement).where(
            DistributionSettlement.source_id == source_id,
            DistributionSettlement.period == period,
            DistributionSettlement.status != "void",
        )
    )
    if existing:
        return existing

    deferred = await db.scalar(
        select(DistributionSettlement)
        .where(
            DistributionSettlement.source_id == source_id,
            DistributionSettlement.status == "deferred",
            DistributionSettlement.carried_to_settlement_id.is_(None),
            DistributionSettlement.period < period,
            DistributionSettlement.carry_out_amount > 0,
        )
        .order_by(DistributionSettlement.period.desc(), DistributionSettlement.generated_at.desc())
        .with_for_update()
    )
    carry_in_amount = round(float(deferred.carry_out_amount or 0.0), 6) if deferred else 0.0
    result = await db.execute(
        select(DistributionRevenueEvent)
        .where(
            DistributionRevenueEvent.source_id == source_id,
            DistributionRevenueEvent.source_type_snapshot == SOURCE_TYPE_PARTNER,
            DistributionRevenueEvent.status == ACTIVE,
            DistributionRevenueEvent.settlement_id == None,
            DistributionRevenueEvent.occurred_at >= start,
            DistributionRevenueEvent.occurred_at < end,
        )
        .order_by(DistributionRevenueEvent.occurred_at.asc(), DistributionRevenueEvent.id.asc())
        .with_for_update()
    )
    events = result.scalars().all()

    revenue_amount = round(sum(float(e.commissionable_amount or 0.0) for e in events), 6)
    commission_amount = round(sum(float(e.commission_amount_snapshot or 0.0) for e in events), 6)
    blended_rate = round(commission_amount / revenue_amount, 6) if revenue_amount else 0.0
    final_amount = round(commission_amount, 6)
    payable_amount = round(final_amount + carry_in_amount, 6)
    settlement = DistributionSettlement(
        id=str(uuid.uuid4()),
        source_id=source_id,
        period=period,
        revenue_amount=revenue_amount,
        commission_rate=blended_rate,
        commission_amount=commission_amount,
        adjustment_amount=0.0,
        final_amount=final_amount,
        carry_in_amount=carry_in_amount,
        carry_out_amount=0.0,
        payable_amount=payable_amount,
        minimum_payout_amount=100.0,
        carried_from_settlement_id=deferred.id if deferred else None,
        tax_policy="individual_labor" if source.payout_recipient_type == "individual" else ("invoice_company" if source.invoice_required else "manual"),
        tax_status="pending",
        invoice_status="pending" if source.invoice_required else "not_required",
        status="draft",
        generated_by=operator,
        generated_at=now_shanghai(),
        remark=remark,
    )
    db.add(settlement)
    await db.flush()
    if deferred:
        deferred.carried_to_settlement_id = settlement.id

    for event in events:
        event.settlement_id = settlement.id
        db.add(
            DistributionSettlementLine(
                id=str(uuid.uuid4()),
                settlement_id=settlement.id,
                revenue_event_id=event.id,
                event_type=event.event_type,
                user_id=event.user_id,
                reference_no=event.reference_no,
                commissionable_amount=float(event.commissionable_amount or 0.0),
                commission_rate=float(event.commission_rate_snapshot or 0.0),
                commission_amount=float(event.commission_amount_snapshot or 0.0),
                occurred_at=event.occurred_at,
            )
        )
    await db.flush()
    return settlement
