import csv
import io
import json
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user, require_super_admin
from app.database import get_db
from app.models.balance_adjustment import BalanceAdjustment
from app.models.config import AuditLog
from app.models.organization import Organization
from app.models.payment import Payment
from app.models.user import User
from app.api.payment import _alipay_trade_refund, _alipay_refund_query, _parse_alipay_datetime
from app.config import now_shanghai

router = APIRouter(prefix="/payments", tags=["支付管理"])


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


def _build_filters(
    *,
    q: str | None,
    status: str | None,
    payment_method: str | None,
    start_date: str | None,
    end_date: str | None,
):
    start_dt = _parse_date_start(start_date)
    end_dt = _parse_date_end(end_date)

    filters = []
    keyword = (q or "").strip()
    if keyword:
        like = f"%{keyword}%"
        filters.append(
            or_(
                Payment.order_no.ilike(like),
                Payment.trade_no.ilike(like),
                User.username.ilike(like),
                Organization.name.ilike(like),
            )
        )
    if status:
        filters.append(Payment.status == status)
    if payment_method:
        filters.append(Payment.payment_method == payment_method)
    if start_dt:
        filters.append(Payment.created_at >= start_dt)
    if end_dt:
        filters.append(Payment.created_at < end_dt)
    return filters


def _payment_row_to_dict(payment, username, org_name) -> dict:
    return {
        "id": payment.id,
        "order_no": payment.order_no,
        "amount": payment.amount,
        "status": payment.status,
        "refund_status": payment.refund_status,
        "refund_amount": float(payment.refund_amount or 0.0),
        "refund_reason": payment.refund_reason,
        "refund_request_no": payment.refund_request_no,
        "payment_method": payment.payment_method,
        "qr_code_url": payment.qr_code_url,
        "trade_no": payment.trade_no,
        "user_id": payment.user_id,
        "username": username,
        "org_id": payment.org_id,
        "org_name": org_name or "",
        "created_at": payment.created_at,
        "paid_at": payment.paid_at,
        "refunded_at": payment.refunded_at,
    }


@router.get("")
async def list_payments(
    q: str | None = Query(default=None, description="订单号 / 用户名 / 组织名关键词"),
    status: str | None = Query(default=None, description="pending/paid/failed/refunded"),
    payment_method: str | None = Query(default=None, description="alipay/wechat"),
    start_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    end_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    filters = _build_filters(
        q=q,
        status=status,
        payment_method=payment_method,
        start_date=start_date,
        end_date=end_date,
    )

    base_query = (
        select(Payment, User.username, Organization.name.label("org_name"))
        .join(User, Payment.user_id == User.id)
        .outerjoin(Organization, Payment.org_id == Organization.id)
    )
    count_query = (
        select(func.count(Payment.id))
        .select_from(Payment)
        .join(User, Payment.user_id == User.id)
        .outerjoin(Organization, Payment.org_id == Organization.id)
    )
    summary_query = (
        select(
            func.count(Payment.id),
            func.coalesce(func.sum(Payment.amount), 0.0),
            func.coalesce(func.sum(case((Payment.status == "paid", Payment.amount), else_=0.0)), 0.0),
            func.coalesce(func.sum(case((Payment.status == "pending", 1), else_=0)), 0),
            func.coalesce(func.sum(case((Payment.status == "refunded", 1), else_=0)), 0),
        )
        .select_from(Payment)
        .join(User, Payment.user_id == User.id)
        .outerjoin(Organization, Payment.org_id == Organization.id)
    )
    if filters:
        base_query = base_query.where(and_(*filters))
        count_query = count_query.where(and_(*filters))
        summary_query = summary_query.where(and_(*filters))

    total = (await db.execute(count_query)).scalar() or 0
    total_count, total_amount, paid_amount, pending_count, refunded_count = (await db.execute(summary_query)).one()
    result = await db.execute(
        base_query
        .order_by(Payment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = result.all()

    items = [_payment_row_to_dict(payment, username, org_name) for payment, username, org_name in rows]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": {
            "total": int(total_count or 0),
            "total_amount": float(total_amount or 0.0),
            "paid_amount": float(paid_amount or 0.0),
            "pending": int(pending_count or 0),
            "refunded": int(refunded_count or 0),
        },
    }


@router.get("/export")
async def export_payments(
    q: str | None = Query(default=None),
    status: str | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    filters = _build_filters(
        q=q,
        status=status,
        payment_method=payment_method,
        start_date=start_date,
        end_date=end_date,
    )
    query = (
        select(Payment, User.username, Organization.name.label("org_name"))
        .join(User, Payment.user_id == User.id)
        .outerjoin(Organization, Payment.org_id == Organization.id)
        .order_by(Payment.created_at.desc())
    )
    if filters:
        query = query.where(and_(*filters))
    rows = (await db.execute(query)).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["订单号", "金额", "支付方式", "状态", "用户", "组织", "第三方交易号", "创建时间", "支付时间"])
    for payment, username, org_name in rows:
        item = _payment_row_to_dict(payment, username, org_name)
        writer.writerow([
            item["order_no"],
            item["amount"],
            item["payment_method"],
            item["status"],
            item["username"],
            item["org_name"],
            item["trade_no"],
            item["created_at"].strftime("%Y-%m-%d %H:%M:%S") if item["created_at"] else "",
            item["paid_at"].strftime("%Y-%m-%d %H:%M:%S") if item["paid_at"] else "",
        ])

    output.seek(0)
    filename = f"payments_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{payment_id}")
async def get_payment_detail(
    payment_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    result = await db.execute(
        select(Payment, User.username, User.email, Organization.name.label("org_name"))
        .join(User, Payment.user_id == User.id)
        .outerjoin(Organization, Payment.org_id == Organization.id)
        .where(Payment.id == payment_id)
    )
    row = result.one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="支付订单不存在")

    payment, username, email, org_name = row
    return {
        "id": payment.id,
        "order_no": payment.order_no,
        "amount": payment.amount,
        "status": payment.status,
        "refund_status": payment.refund_status,
        "refund_amount": float(payment.refund_amount or 0.0),
        "refund_reason": payment.refund_reason,
        "refund_request_no": payment.refund_request_no,
        "refund_operator": payment.refund_operator,
        "payment_method": payment.payment_method,
        "qr_code_url": payment.qr_code_url,
        "trade_no": payment.trade_no,
        "user_id": payment.user_id,
        "username": username,
        "user_email": email or "",
        "org_id": payment.org_id,
        "org_name": org_name or "",
        "created_at": payment.created_at,
        "paid_at": payment.paid_at,
        "refunded_at": payment.refunded_at,
    }


@router.post("/{payment_id}/refund")
async def refund_payment(
    payment_id: str,
    data: dict,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    await require_super_admin(admin)
    reason = str((data or {}).get("reason") or "").strip()
    if not reason:
        raise HTTPException(status_code=400, detail="退款原因不能为空")

    result = await db.execute(
        select(Payment).where(Payment.id == payment_id).with_for_update()
    )
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="支付订单不存在")
    if payment.status != "paid":
        raise HTTPException(status_code=400, detail="当前订单状态不支持退款")
    if payment.refund_status in {"processing", "success"}:
        raise HTTPException(status_code=400, detail="当前订单已在退款处理中或已退款成功")
    if payment.order_no.startswith("SUB-"):
        raise HTTPException(status_code=400, detail="订阅订单暂不支持在这里执行退款")
    if payment.payment_method != "alipay":
        raise HTTPException(status_code=400, detail="当前版本仅支持支付宝原路退款")
    if not payment.trade_no and not payment.order_no:
        raise HTTPException(status_code=400, detail="支付订单缺少退款所需的交易号")

    refund_amount = round(float(payment.amount or 0.0), 2)
    refund_request_no = payment.refund_request_no or f"RF{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:10].upper()}"

    if payment.org_id:
        result = await db.execute(
            select(Organization).where(Organization.id == payment.org_id).with_for_update()
        )
        org = result.scalar_one_or_none()
        if not org:
            raise HTTPException(status_code=404, detail="关联组织不存在")
        balance_before = float(org.balance or 0.0)
        if balance_before < float(payment.amount or 0.0):
            raise HTTPException(status_code=400, detail="当前组织余额不足，无法执行退款")
        target = org
        target_type = "org"
        target_name = org.name
        org.balance = balance_before
        balance_after = float(org.balance or 0.0)
    else:
        result = await db.execute(
            select(User).where(User.id == payment.user_id).with_for_update()
        )
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=404, detail="关联用户不存在")
        balance_before = float(user.balance or 0.0)
        if balance_before < float(payment.amount or 0.0):
            raise HTTPException(status_code=400, detail="当前用户余额不足，无法执行退款")
        target = user
        target_type = "user"
        target_name = user.username
        user.balance = balance_before
        balance_after = float(user.balance or 0.0)
    payment.refund_status = "processing"
    payment.refund_request_no = refund_request_no
    payment.refund_reason = reason
    payment.refund_operator = admin.username
    await db.flush()

    try:
        refund_resp, refund_result = await _alipay_trade_refund(
            out_trade_no=payment.order_no,
            trade_no=payment.trade_no,
            refund_amount=refund_amount,
            refund_reason=reason,
            out_request_no=refund_request_no,
            query_options=["refund_detail_item_list"],
        )
    except Exception as exc:
        payment.refund_status = "unknown"
        payment.refund_response = json.dumps({"error": str(exc)}, ensure_ascii=False)
        await db.commit()
        raise HTTPException(status_code=502, detail="支付宝退款请求失败，请稍后通过退款查询确认") from exc

    payload_to_store = {
        "refund": refund_resp,
    }
    success = refund_result.get("code") == "10000" and refund_result.get("fund_change") == "Y"
    if not success and refund_result.get("code") == "10000":
        try:
            query_resp, query_result = await _alipay_refund_query(
                out_trade_no=payment.order_no,
                trade_no=payment.trade_no,
                out_request_no=refund_request_no,
            )
            payload_to_store["query"] = query_resp
            query_amount = float(query_result.get("refund_amount") or 0.0)
            success = query_result.get("code") == "10000" and query_amount > 0
            if success and not refund_result.get("gmt_refund_pay"):
                refund_result = {**refund_result, **query_result}
        except Exception as exc:
            payload_to_store["query_error"] = str(exc)

    payment.refund_response = json.dumps(payload_to_store, ensure_ascii=False)

    if success:
        target.balance = balance_before - refund_amount
        balance_after = float(target.balance or 0.0)
        payment.status = "refunded"
        payment.refund_status = "success"
        payment.refund_amount = refund_amount
        payment.refunded_at = _parse_alipay_datetime(refund_result.get("gmt_refund_pay")) or now_shanghai()

        adjustment = BalanceAdjustment(
            id=str(uuid.uuid4()),
            user_id=payment.user_id,
            org_id=payment.org_id,
            api_key_id=None,
            request_id=payment.order_no,
            task_id=None,
            adjustment_type="refund",
            direction="debit",
            amount=round(refund_amount, 6),
            balance_before=round(balance_before, 6),
            balance_after=round(balance_after, 6),
            status="applied",
            reason=f"支付宝原路退款：{payment.order_no}；原因：{reason}",
            source="alipay_refund",
            operator=admin.username,
            created_at=now_shanghai(),
        )
        db.add(adjustment)
        db.add(AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="refund_payment",
            target_type="payment",
            target_id=payment.id,
            target_name=payment.order_no,
            detail=f"支付宝原路退款 ¥{refund_amount:.2f}，对象={target_type}:{target_name}，原因：{reason}",
            ip=request.client.host if request.client else None,
        ))
        from app.core.distribution import create_sales_recharge_refund_event
        await create_sales_recharge_refund_event(db, payment)
        await db.commit()
        return {"message": "退款成功", "refund_status": "success", "refund_request_no": refund_request_no}

    payment.refund_status = "failed" if refund_result.get("code") not in {"10000"} else "unknown"
    await db.commit()

    sub_msg = refund_result.get("sub_msg") or refund_result.get("msg") or "支付宝退款未成功"
    raise HTTPException(status_code=400, detail=sub_msg)


@router.post("/manual-adjust")
async def manual_adjust_balance(
    data: dict,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    await require_super_admin(admin)
    object_type = str((data or {}).get("object_type") or "").strip()
    target_id = str((data or {}).get("target_id") or "").strip()
    biz_type = str((data or {}).get("biz_type") or "adjustment").strip()
    direction = str((data or {}).get("direction") or "").strip()
    reason = str((data or {}).get("reason") or "").strip()
    amount_raw = (data or {}).get("amount")
    try:
        amount = float(amount_raw or 0.0)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="调账金额格式错误") from exc
    if object_type not in {"user", "org"}:
        raise HTTPException(status_code=400, detail="调账对象类型错误")
    if biz_type not in {"adjustment", "compensation"}:
        raise HTTPException(status_code=400, detail="业务类型错误")
    if direction not in {"credit", "debit"}:
        raise HTTPException(status_code=400, detail="调账方向错误")
    if biz_type == "compensation" and direction != "credit":
        raise HTTPException(status_code=400, detail="补偿入账仅支持增加余额")
    if amount <= 0:
        raise HTTPException(status_code=400, detail="调账金额必须大于 0")
    if not target_id:
        raise HTTPException(status_code=400, detail="调账对象不能为空")
    if not reason:
        raise HTTPException(status_code=400, detail="调账原因不能为空")

    if object_type == "org":
        result = await db.execute(
            select(Organization).where(Organization.id == target_id).with_for_update()
        )
        target = result.scalar_one_or_none()
        if not target:
            raise HTTPException(status_code=404, detail="组织不存在")
        balance_before = float(target.balance or 0.0)
        if direction == "debit" and balance_before < amount:
            raise HTTPException(status_code=400, detail="当前组织余额不足，无法扣减")
        target.balance = balance_before + amount if direction == "credit" else balance_before - amount
        balance_after = float(target.balance or 0.0)
        target_name = target.name
        user_id = None
        org_id = target.id
    else:
        result = await db.execute(
            select(User).where(User.id == target_id).with_for_update()
        )
        target = result.scalar_one_or_none()
        if not target:
            raise HTTPException(status_code=404, detail="用户不存在")
        balance_before = float(target.balance or 0.0)
        if direction == "debit" and balance_before < amount:
            raise HTTPException(status_code=400, detail="当前用户余额不足，无法扣减")
        target.balance = balance_before + amount if direction == "credit" else balance_before - amount
        balance_after = float(target.balance or 0.0)
        target_name = target.username
        user_id = target.id
        org_id = target.org_id

    adjustment = BalanceAdjustment(
        id=str(uuid.uuid4()),
        user_id=user_id,
        org_id=org_id,
        api_key_id=None,
        request_id=None,
        task_id=None,
        adjustment_type="manual",
        direction=direction,
        amount=round(amount, 6),
        balance_before=round(balance_before, 6),
        balance_after=round(balance_after, 6),
        status="applied",
        reason=reason,
        source="compensation" if biz_type == "compensation" else "manual",
        operator=admin.username,
        created_at=now_shanghai(),
    )
    db.add(adjustment)
    if object_type == "user" and biz_type == "compensation" and direction == "credit":
        from app.core.distribution import add_non_commissionable_credit
        await add_non_commissionable_credit(
            db,
            user_id=user_id,
            amount=amount,
            source_type="compensation",
            source_id=adjustment.id,
        )
    db.add(AuditLog(
        user_id=admin.id,
        username=admin.username,
        action="manual_balance_adjust",
        target_type=object_type,
        target_id=target_id,
        target_name=target_name,
        detail=f"{'补偿入账' if biz_type == 'compensation' else '手工调账'} {direction} ¥{amount:.2f}，原因：{reason}",
        ip=request.client.host if request.client else None,
    ))
    await db.commit()
    return {"message": "操作成功"}
