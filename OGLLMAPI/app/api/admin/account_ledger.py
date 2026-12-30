import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, case, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_super_admin
from app.database import get_db
from app.models.balance_adjustment import BalanceAdjustment
from app.models.organization import Organization
from app.models.payment import Payment, RechargeRecord
from app.models.user import User

router = APIRouter(prefix="/account-ledger", tags=["账务流水"])


def _parse_date_start(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="开始日期格式错误，请使用 YYYY-MM-DD") from exc


def _parse_date_end(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d") + timedelta(days=1)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="结束日期格式错误，请使用 YYYY-MM-DD") from exc


def _build_ledger_subquery():
    recharge_entry_type = case(
        (RechargeRecord.type == "payment", literal("payment")),
        (RechargeRecord.type == "gift", literal("compensation")),
        else_=literal("recharge"),
    )
    recharge_object_type = case(
        (RechargeRecord.org_id.isnot(None), literal("org")),
        else_=literal("user"),
    )
    recharge_reference_no = func.coalesce(Payment.order_no, RechargeRecord.id, "")

    recharge_query = (
        select(
            RechargeRecord.id.label("id"),
            recharge_entry_type.label("entry_type"),
            literal("in").label("direction"),
            RechargeRecord.amount.label("amount"),
            literal("CNY").label("currency"),
            RechargeRecord.user_id.label("user_id"),
            func.coalesce(User.username, "").label("username"),
            RechargeRecord.org_id.label("org_id"),
            func.coalesce(Organization.name, "").label("org_name"),
            recharge_object_type.label("object_type"),
            RechargeRecord.payment_id.label("payment_id"),
            RechargeRecord.id.label("recharge_record_id"),
            literal("").label("request_id"),
            literal("").label("task_id"),
            func.coalesce(RechargeRecord.operator, "").label("operator"),
            func.coalesce(RechargeRecord.remark, "").label("remark"),
            func.coalesce(Payment.order_no, "").label("order_no"),
            func.coalesce(Payment.payment_method, "").label("payment_method"),
            func.coalesce(Payment.status, "").label("status"),
            func.coalesce(Payment.trade_no, "").label("trade_no"),
            recharge_reference_no.label("reference_no"),
            RechargeRecord.type.label("source_type"),
            RechargeRecord.created_at.label("created_at"),
        )
        .select_from(RechargeRecord)
        .outerjoin(User, RechargeRecord.user_id == User.id)
        .outerjoin(Organization, RechargeRecord.org_id == Organization.id)
        .outerjoin(Payment, RechargeRecord.payment_id == Payment.id)
    )

    adjustment_entry_type = case(
        (BalanceAdjustment.adjustment_type.in_(["pre_consume", "settle_charge"]), literal("usage_charge")),
        (BalanceAdjustment.adjustment_type.in_(["settle_refund", "refund"]), literal("refund")),
        (
            and_(
                BalanceAdjustment.adjustment_type == "manual",
                BalanceAdjustment.source == "compensation",
            ),
            literal("compensation"),
        ),
        else_=literal("adjustment"),
    )
    adjustment_direction = case(
        (BalanceAdjustment.direction == "credit", literal("in")),
        else_=literal("out"),
    )
    adjustment_object_type = case(
        (BalanceAdjustment.org_id.isnot(None), literal("org")),
        else_=literal("user"),
    )
    adjustment_reference_no = func.coalesce(
        BalanceAdjustment.request_id,
        BalanceAdjustment.task_id,
        BalanceAdjustment.id,
        "",
    )

    adjustment_query = (
        select(
            BalanceAdjustment.id.label("id"),
            adjustment_entry_type.label("entry_type"),
            adjustment_direction.label("direction"),
            BalanceAdjustment.amount.label("amount"),
            literal("CNY").label("currency"),
            BalanceAdjustment.user_id.label("user_id"),
            func.coalesce(User.username, "").label("username"),
            BalanceAdjustment.org_id.label("org_id"),
            func.coalesce(Organization.name, "").label("org_name"),
            adjustment_object_type.label("object_type"),
            literal(None).label("payment_id"),
            literal(None).label("recharge_record_id"),
            func.coalesce(BalanceAdjustment.request_id, "").label("request_id"),
            func.coalesce(BalanceAdjustment.task_id, "").label("task_id"),
            func.coalesce(BalanceAdjustment.operator, "").label("operator"),
            func.coalesce(BalanceAdjustment.reason, "").label("remark"),
            func.coalesce(Payment.order_no, "").label("order_no"),
            func.coalesce(Payment.payment_method, "").label("payment_method"),
            func.coalesce(BalanceAdjustment.status, "").label("status"),
            func.coalesce(Payment.trade_no, "").label("trade_no"),
            adjustment_reference_no.label("reference_no"),
            BalanceAdjustment.adjustment_type.label("source_type"),
            BalanceAdjustment.created_at.label("created_at"),
        )
        .select_from(BalanceAdjustment)
        .outerjoin(User, BalanceAdjustment.user_id == User.id)
        .outerjoin(Organization, BalanceAdjustment.org_id == Organization.id)
        .outerjoin(Payment, BalanceAdjustment.request_id == Payment.order_no)
    )

    return union_all(recharge_query, adjustment_query).subquery("account_ledger_view")


def _apply_filters(
    query,
    ledger,
    *,
    q: str | None,
    entry_type: str | None,
    direction: str | None,
    object_type: str | None,
    operator: str | None,
    start_date: str | None,
    end_date: str | None,
):
    filters = []
    keyword = (q or "").strip()
    if keyword:
        like = f"%{keyword}%"
        filters.append(
            or_(
                ledger.c.id.ilike(like),
                ledger.c.username.ilike(like),
                ledger.c.org_name.ilike(like),
                ledger.c.order_no.ilike(like),
                ledger.c.request_id.ilike(like),
                ledger.c.reference_no.ilike(like),
                ledger.c.operator.ilike(like),
                ledger.c.remark.ilike(like),
            )
        )
    if entry_type:
        filters.append(ledger.c.entry_type == entry_type)
    if direction:
        filters.append(ledger.c.direction == direction)
    if object_type:
        filters.append(ledger.c.object_type == object_type)
    if operator:
        filters.append(ledger.c.operator == operator)

    start_dt = _parse_date_start(start_date)
    end_dt = _parse_date_end(end_date)
    if start_dt:
        filters.append(ledger.c.created_at >= start_dt)
    if end_dt:
        filters.append(ledger.c.created_at < end_dt)

    if filters:
        query = query.where(and_(*filters))
    return query


def _entry_type_label(entry_type: str, source_type: str, remark: str) -> str:
    remark_text = remark or ""
    if entry_type == "payment":
        return "在线支付到账"
    if entry_type == "recharge":
        if source_type == "gift" or "体验金" in remark_text:
            return "体验金充值"
        return "后台充值"
    if entry_type == "usage_charge":
        if source_type == "pre_consume":
            return "预扣金额"
        if source_type == "settle_charge":
            return "结算扣费"
        return "用量扣费"
    if entry_type == "refund":
        if source_type == "settle_refund":
            return "结算退款"
        return "退款返还"
    if entry_type == "compensation":
        return "补偿入账"
    if entry_type == "adjustment":
        return "手工调账"
    return entry_type or "未知"


def _row_to_dict(row) -> dict:
    item = dict(row)
    item["amount"] = float(item.get("amount") or 0.0)
    if item.get("entry_type") == "refund" and item.get("order_no"):
        refund_order = item.get("order_no") or ""
        item["reference_no"] = f"退款订单 {refund_order}"
    item["entry_type_label"] = _entry_type_label(
        item.get("entry_type") or "",
        item.get("source_type") or "",
        item.get("remark") or "",
    )
    return item


@router.get("")
async def list_account_ledger(
    q: str | None = Query(default=None, description="流水ID / 用户 / 组织 / 订单 / request_id"),
    entry_type: str | None = Query(default=None, description="payment/recharge/usage_charge/refund/compensation/adjustment"),
    direction: str | None = Query(default=None, description="in/out"),
    object_type: str | None = Query(default=None, description="user/org"),
    operator: str | None = Query(default=None, description="操作人"),
    start_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    end_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    ledger = _build_ledger_subquery()

    list_query = _apply_filters(
        select(ledger),
        ledger,
        q=q,
        entry_type=entry_type,
        direction=direction,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    )
    count_query = _apply_filters(
        select(func.count()).select_from(ledger),
        ledger,
        q=q,
        entry_type=entry_type,
        direction=direction,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    )
    summary_query = _apply_filters(
        select(
            func.coalesce(func.sum(case((ledger.c.direction == "in", ledger.c.amount), else_=0.0)), 0.0).label("total_in"),
            func.coalesce(func.sum(case((ledger.c.direction == "out", ledger.c.amount), else_=0.0)), 0.0).label("total_out"),
        ).select_from(ledger),
        ledger,
        q=q,
        entry_type=entry_type,
        direction=direction,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    )
    type_summary_query = _apply_filters(
        select(
            ledger.c.entry_type,
            func.count().label("count"),
            func.coalesce(func.sum(ledger.c.amount), 0.0).label("amount"),
        )
        .select_from(ledger)
        .group_by(ledger.c.entry_type),
        ledger,
        q=q,
        entry_type=entry_type,
        direction=direction,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    )
    operator_query = (
        select(ledger.c.operator)
        .where(ledger.c.operator != "")
        .distinct()
        .order_by(ledger.c.operator.asc())
    )

    total = int((await db.execute(count_query)).scalar() or 0)
    total_in, total_out = (await db.execute(summary_query)).one()
    rows = (
        await db.execute(
            list_query
            .order_by(ledger.c.created_at.desc(), ledger.c.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).mappings().all()
    type_rows = (await db.execute(type_summary_query)).all()
    operators = [row[0] for row in (await db.execute(operator_query)).all() if row[0]]

    items = [_row_to_dict(row) for row in rows]
    type_summary = [
        {
            "entry_type": entry,
            "entry_type_label": _entry_type_label(entry or "", "", ""),
            "count": int(count or 0),
            "amount": float(amount or 0.0),
        }
        for entry, count, amount in type_rows
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": {
            "total_in": float(total_in or 0.0),
            "total_out": float(total_out or 0.0),
            "net_amount": float((total_in or 0.0) - (total_out or 0.0)),
            "type_summary": type_summary,
        },
        "operators": operators,
    }


@router.get("/export")
async def export_account_ledger(
    q: str | None = Query(default=None),
    entry_type: str | None = Query(default=None),
    direction: str | None = Query(default=None),
    object_type: str | None = Query(default=None),
    operator: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    ledger = _build_ledger_subquery()
    query = _apply_filters(
        select(ledger),
        ledger,
        q=q,
        entry_type=entry_type,
        direction=direction,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    ).order_by(ledger.c.created_at.desc(), ledger.c.id.desc())

    rows = (await db.execute(query)).mappings().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "流水ID", "类型", "方向", "金额", "币种", "用户", "组织", "操作人", "订单号",
        "请求ID", "关联编号", "来源类型", "状态", "备注", "创建时间",
    ])
    for row in rows:
        item = _row_to_dict(row)
        writer.writerow([
            item["id"],
            item["entry_type_label"],
            "收入" if item["direction"] == "in" else "支出",
            item["amount"],
            item["currency"],
            item["username"],
            item["org_name"],
            item["operator"],
            item["order_no"],
            item["request_id"],
            item["reference_no"],
            item["source_type"],
            item["status"],
            item["remark"],
            item["created_at"].strftime("%Y-%m-%d %H:%M:%S") if item["created_at"] else "",
        ])

    output.seek(0)
    filename = f"account_ledger_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
