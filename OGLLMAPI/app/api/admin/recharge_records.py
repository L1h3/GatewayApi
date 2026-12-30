import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_super_admin
from app.database import get_db
from app.models.organization import Organization
from app.models.payment import Payment, RechargeRecord
from app.models.user import User

router = APIRouter(prefix="/recharge-records", tags=["充值台账"])


def _optional_str(raw) -> str | None:
    if raw is None:
        return None
    default = getattr(raw, "default", raw)
    if default is None:
        return None
    return str(default)


def _parse_date_start(raw: str | None) -> datetime | None:
    raw = _optional_str(raw)
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="开始日期格式错误，请使用 YYYY-MM-DD") from exc


def _parse_date_end(raw: str | None) -> datetime | None:
    raw = _optional_str(raw)
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d") + timedelta(days=1)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="结束日期格式错误，请使用 YYYY-MM-DD") from exc


def _build_filters(
    *,
    q: str | None,
    record_type: str | None,
    object_type: str | None,
    operator: str | None,
    start_date: str | None,
    end_date: str | None,
):
    filters = []
    q = _optional_str(q)
    record_type = _optional_str(record_type)
    object_type = _optional_str(object_type)
    operator = _optional_str(operator)

    keyword = (q or "").strip()
    if keyword:
        like = f"%{keyword}%"
        filters.append(
            or_(
                RechargeRecord.id.ilike(like),
                RechargeRecord.remark.ilike(like),
                RechargeRecord.operator.ilike(like),
                Payment.order_no.ilike(like),
                User.username.ilike(like),
                Organization.name.ilike(like),
            )
        )

    if record_type:
        filters.append(RechargeRecord.type == record_type)
    if object_type == "user":
        filters.append(RechargeRecord.user_id.isnot(None))
    elif object_type == "org":
        filters.append(RechargeRecord.org_id.isnot(None))
    if operator:
        filters.append(RechargeRecord.operator == operator)

    start_dt = _parse_date_start(start_date)
    end_dt = _parse_date_end(end_date)
    if start_dt:
        filters.append(RechargeRecord.created_at >= start_dt)
    if end_dt:
        filters.append(RechargeRecord.created_at < end_dt)
    return filters


def _type_label(record_type: str, operator: str | None, remark: str | None) -> str:
    operator_text = (operator or "").lower()
    remark_text = remark or ""
    if record_type == "payment":
        return "在线支付到账"
    if record_type == "gift":
        return "体验金赠送"
    if operator_text == "[dev]mock":
        return "开发环境模拟充值"
    if "体验金" in remark_text:
        return "体验金赠送"
    if "补偿" in remark_text:
        return "手工补偿"
    if record_type == "manual":
        return "手工充值"
    return record_type or "未知"


def _row_to_dict(row) -> dict:
    record, username, org_name, order_no, payment_status, payment_method, trade_no = row
    object_type = "org" if record.org_id else "user"
    return {
        "id": record.id,
        "type": record.type,
        "type_label": _type_label(record.type, record.operator, record.remark),
        "amount": record.amount,
        "user_id": record.user_id,
        "username": username or "",
        "org_id": record.org_id,
        "org_name": org_name or "",
        "object_type": object_type,
        "operator": record.operator or "",
        "remark": record.remark or "",
        "payment_id": record.payment_id,
        "order_no": order_no or "",
        "payment_status": payment_status or "",
        "payment_method": payment_method or "",
        "trade_no": trade_no or "",
        "created_at": record.created_at,
    }


@router.get("")
async def list_recharge_records(
    q: str | None = Query(default=None, description="记录ID / 用户 / 组织 / 订单号 / 备注"),
    record_type: str | None = Query(default=None, description="payment/manual"),
    object_type: str | None = Query(default=None, description="user/org"),
    operator: str | None = Query(default=None, description="操作人"),
    start_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    end_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    filters = _build_filters(
        q=q,
        record_type=record_type,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    )

    base_query = (
        select(
            RechargeRecord,
            User.username,
            Organization.name.label("org_name"),
            Payment.order_no,
            Payment.status.label("payment_status"),
            Payment.payment_method,
            Payment.trade_no,
        )
        .outerjoin(User, RechargeRecord.user_id == User.id)
        .outerjoin(Organization, RechargeRecord.org_id == Organization.id)
        .outerjoin(Payment, RechargeRecord.payment_id == Payment.id)
    )
    count_query = (
        select(
            func.count(RechargeRecord.id),
            func.coalesce(func.sum(RechargeRecord.amount), 0.0),
        )
        .select_from(RechargeRecord)
        .outerjoin(User, RechargeRecord.user_id == User.id)
        .outerjoin(Organization, RechargeRecord.org_id == Organization.id)
        .outerjoin(Payment, RechargeRecord.payment_id == Payment.id)
    )
    type_summary_query = (
        select(RechargeRecord.type, func.count(RechargeRecord.id), func.coalesce(func.sum(RechargeRecord.amount), 0.0))
        .select_from(RechargeRecord)
        .outerjoin(User, RechargeRecord.user_id == User.id)
        .outerjoin(Organization, RechargeRecord.org_id == Organization.id)
        .outerjoin(Payment, RechargeRecord.payment_id == Payment.id)
        .group_by(RechargeRecord.type)
    )
    operator_query = (
        select(RechargeRecord.operator)
        .where(RechargeRecord.operator.isnot(None))
        .distinct()
        .order_by(RechargeRecord.operator.asc())
    )

    if filters:
        condition = and_(*filters)
        base_query = base_query.where(condition)
        count_query = count_query.where(condition)
        type_summary_query = type_summary_query.where(condition)

    total, total_amount = (await db.execute(count_query)).one()
    rows = (
        await db.execute(
            base_query
            .order_by(RechargeRecord.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    type_rows = (await db.execute(type_summary_query)).all()
    operators = [row[0] for row in (await db.execute(operator_query)).all() if row[0]]

    items = [_row_to_dict(row) for row in rows]
    type_summary = [
        {
            "type": type_name,
            "type_label": _type_label(type_name, None, None),
            "count": count,
            "amount": float(amount or 0.0),
        }
        for type_name, count, amount in type_rows
    ]

    return {
        "items": items,
        "total": int(total or 0),
        "page": page,
        "page_size": page_size,
        "summary": {
            "total_amount": float(total_amount or 0.0),
            "type_summary": type_summary,
        },
        "operators": operators,
    }


@router.get("/export")
async def export_recharge_records(
    q: str | None = Query(default=None),
    record_type: str | None = Query(default=None),
    object_type: str | None = Query(default=None),
    operator: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    filters = _build_filters(
        q=q,
        record_type=record_type,
        object_type=object_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
    )

    query = (
        select(
            RechargeRecord,
            User.username,
            Organization.name.label("org_name"),
            Payment.order_no,
            Payment.status.label("payment_status"),
            Payment.payment_method,
            Payment.trade_no,
        )
        .outerjoin(User, RechargeRecord.user_id == User.id)
        .outerjoin(Organization, RechargeRecord.org_id == Organization.id)
        .outerjoin(Payment, RechargeRecord.payment_id == Payment.id)
        .order_by(RechargeRecord.created_at.desc())
    )
    if filters:
        query = query.where(and_(*filters))

    rows = (await db.execute(query)).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["记录ID", "类型", "金额", "对象", "用户", "组织", "操作人", "备注", "关联订单号", "支付状态", "支付方式", "第三方流水号", "创建时间"])
    for row in rows:
        item = _row_to_dict(row)
        writer.writerow([
            item["id"],
            item["type_label"],
            item["amount"],
            "组织" if item["object_type"] == "org" else "用户",
            item["username"],
            item["org_name"],
            item["operator"],
            item["remark"],
            item["order_no"],
            item["payment_status"],
            item["payment_method"],
            item["trade_no"],
            item["created_at"].strftime("%Y-%m-%d %H:%M:%S") if item["created_at"] else "",
        ])

    output.seek(0)
    filename = f"recharge_records_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{record_id}")
async def get_recharge_record_detail(
    record_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    row = (
        await db.execute(
            select(
                RechargeRecord,
                User.username,
                User.email,
                Organization.name.label("org_name"),
                Payment.order_no,
                Payment.status.label("payment_status"),
                Payment.payment_method,
                Payment.trade_no,
                Payment.paid_at,
            )
            .outerjoin(User, RechargeRecord.user_id == User.id)
            .outerjoin(Organization, RechargeRecord.org_id == Organization.id)
            .outerjoin(Payment, RechargeRecord.payment_id == Payment.id)
            .where(RechargeRecord.id == record_id)
        )
    ).one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="充值记录不存在")

    record, username, email, org_name, order_no, payment_status, payment_method, trade_no, paid_at = row
    return {
        "id": record.id,
        "type": record.type,
        "type_label": _type_label(record.type, record.operator, record.remark),
        "amount": record.amount,
        "user_id": record.user_id,
        "username": username or "",
        "user_email": email or "",
        "org_id": record.org_id,
        "org_name": org_name or "",
        "object_type": "org" if record.org_id else "user",
        "operator": record.operator or "",
        "remark": record.remark or "",
        "payment_id": record.payment_id,
        "order_no": order_no or "",
        "payment_status": payment_status or "",
        "payment_method": payment_method or "",
        "trade_no": trade_no or "",
        "paid_at": paid_at,
        "created_at": record.created_at,
    }
