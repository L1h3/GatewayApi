import uuid
import json
import logging
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings, now_shanghai
from app.database import get_db, async_session
from app.core.auth import get_current_user
from app.core.payment_crypto import (
    alipay_rsa2_sign,
    alipay_rsa2_verify,
    compute_app_cert_sn,
    compute_root_cert_sn,
    extract_alipay_public_key,
)
from app.models.user import User
from app.models.organization import Organization
from app.models.payment import Payment, RechargeRecord
from app.models.config import AuditLog
from app.schemas.schemas import RechargeRequest

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter(prefix="/payment", tags=["支付"])
CENT = Decimal("0.01")


def _generate_order_no(prefix: str = "OG") -> str:
    """生成订单号: 前缀 + 时间戳 + 随机"""
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    rand = uuid.uuid4().hex[:8].upper()
    return f"{prefix}{ts}{rand}"


def _read_key_file(path: str) -> str:
    """读取密钥/证书文件内容，路径为空时返回空字符串"""
    if not path:
        return ""
    import os
    if not os.path.isfile(path):
        logger.error(f"Key file not found: {path}")
        return ""
    try:
        with open(path, "r") as f:
            return f.read()
    except (OSError, PermissionError) as e:
        logger.error(f"Failed to read key file {path}: {e}")
        return ""


def _parse_alipay_response(resp) -> dict:
    """解析支付宝响应，自动处理 GBK/UTF-8 编码"""
    try:
        return resp.json()
    except (UnicodeDecodeError, Exception):
        return json.loads(resp.content.decode("gbk"))


def _get_alipay_public_key_pem() -> str:
    """获取支付宝公钥 PEM：优先从证书提取，否则从公钥文件读取"""
    cfg = get_settings()
    if cfg.ALIPAY_ALIPAY_CERT_PATH:
        cert_pem = _read_key_file(cfg.ALIPAY_ALIPAY_CERT_PATH)
        if cert_pem:
            return extract_alipay_public_key(cert_pem)
    return _read_key_file(cfg.ALIPAY_PUBLIC_KEY_PATH)


def _alipay_response_key(method: str) -> str:
    return f"{method.replace('.', '_')}_response"


def _parse_alipay_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _parse_amount_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(CENT)
    except (InvalidOperation, TypeError, ValueError):
        return None


def _validate_recharge_amount(value) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise HTTPException(status_code=400, detail="请输入有效的充值金额")

    if amount <= 0:
        raise HTTPException(status_code=400, detail="请输入有效的充值金额")

    amount_in_cents = amount.quantize(CENT)
    if amount != amount_in_cents:
        raise HTTPException(status_code=400, detail="充值金额最多支持两位小数")

    return amount_in_cents


def _format_alipay_amount(value) -> str:
    return f"{Decimal(str(value)).quantize(CENT):.2f}"


async def _alipay_gateway_call(
    method: str,
    biz_content: dict,
    *,
    notify_url: str | None = None,
) -> tuple[dict, dict]:
    cfg = get_settings()
    if not cfg.ALIPAY_APP_ID:
        raise ValueError("支付宝未配置")

    import httpx

    gateway = _get_alipay_gateway()
    params = _build_alipay_common_params(method)
    if notify_url:
        params["notify_url"] = notify_url
    params["biz_content"] = json.dumps(biz_content, ensure_ascii=False)

    private_key_pem = _read_key_file(cfg.ALIPAY_PRIVATE_KEY_PATH)
    params["sign"] = alipay_rsa2_sign(params, private_key_pem)

    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(gateway, params=params)
        resp.raise_for_status()
        resp_data = _parse_alipay_response(resp)
    return resp_data, resp_data.get(_alipay_response_key(method), {}) or {}


async def _alipay_trade_refund(
    *,
    out_trade_no: str | None,
    trade_no: str | None,
    refund_amount: float,
    refund_reason: str,
    out_request_no: str,
    query_options: list[str] | None = None,
) -> tuple[dict, dict]:
    cfg = get_settings()
    biz_content = {
        "refund_amount": f"{float(refund_amount or 0.0):.2f}",
        "refund_reason": refund_reason,
        "out_request_no": out_request_no,
    }
    if trade_no:
        biz_content["trade_no"] = trade_no
    elif out_trade_no:
        biz_content["out_trade_no"] = out_trade_no
    else:
        raise ValueError("trade_no 和 out_trade_no 不能同时为空")
    if query_options:
        biz_content["query_options"] = query_options
    return await _alipay_gateway_call(
        "alipay.trade.refund",
        biz_content,
        notify_url=cfg.ALIPAY_REFUND_NOTIFY_URL or None,
    )


async def _alipay_refund_query(
    *,
    out_trade_no: str | None,
    trade_no: str | None,
    out_request_no: str,
) -> tuple[dict, dict]:
    biz_content = {
        "out_request_no": out_request_no,
    }
    if trade_no:
        biz_content["trade_no"] = trade_no
    elif out_trade_no:
        biz_content["out_trade_no"] = out_trade_no
    else:
        raise ValueError("trade_no 和 out_trade_no 不能同时为空")
    return await _alipay_gateway_call("alipay.trade.fastpay.refund.query", biz_content)


# =============================================
# 支付宝/微信支付 - 扫码支付(Native)
# =============================================


@router.post("/create")
async def create_payment(
    data: RechargeRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """创建支付订单，返回支付二维码URL"""
    if not data.accepted_billing_terms:
        raise HTTPException(status_code=400, detail="请先阅读并同意充值与退款规则")

    if user.org_id and user.role == "user":
        raise HTTPException(status_code=403, detail="组织成员不能自行充值，请联系组织管理员")

    order_no = _generate_order_no()
    amount_decimal = _validate_recharge_amount(data.amount)
    amount = float(amount_decimal)

    if data.payment_method == "wechat":
        raise HTTPException(status_code=400, detail="微信支付已禁用")
    elif data.payment_method == "alipay":
        pay_url = await _create_alipay_page_pay(order_no, amount)
        pay_type = "redirect"  # 支付宝电脑网站支付，跳转收银台
    else:
        raise HTTPException(status_code=400, detail="不支持的支付方式")

    # 先调 API 成功，再写 DB
    payment = Payment(
        id=str(uuid.uuid4()),
        order_no=order_no,
        user_id=user.id,
        org_id=user.org_id,
        amount=amount,
        payment_method=data.payment_method,
        status="pending",
        qr_code_url=pay_url,
    )
    db.add(payment)
    db.add(AuditLog(
        user_id=user.id,
        username=user.username,
        action="billing_terms_consent",
        target_type="payment",
        target_id=payment.id,
        target_name=payment.order_no,
        detail=json.dumps({
            "accepted_billing_terms": bool(data.accepted_billing_terms),
            "legal_versions": data.legal_versions or {},
            "source": "payment_create",
        }, ensure_ascii=False),
    ))
    await db.commit()

    return {
        "order_no": order_no,
        "amount": amount,
        "payment_method": data.payment_method,
        "qr_code_url": pay_url,
        "pay_type": pay_type,
        "status": "pending",
    }


@router.get("/status/{order_no}")
async def query_payment_status(
    order_no: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """查询订单支付状态，pending 订单会主动向支付宝查单"""
    result = await db.execute(
        select(Payment).where(Payment.order_no == order_no, Payment.user_id == user.id)
    )
    payment = result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="订单不存在")

    # 对 pending 且未超时的订单，主动查单
    if (
        payment.status == "pending"
        and payment.payment_method == "alipay"
        and payment.created_at > now_shanghai() - timedelta(hours=2)
    ):
        trade_status = await _alipay_trade_query(payment.order_no)
        if trade_status in ("TRADE_SUCCESS", "TRADE_FINISHED"):
            await _handle_payment_success(payment.order_no, "")
            await db.refresh(payment)

    return {
        "order_no": payment.order_no,
        "amount": payment.amount,
        "status": payment.status,
        "payment_method": payment.payment_method,
        "created_at": payment.created_at,
        "paid_at": payment.paid_at,
    }


@router.get("/history")
async def payment_history(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """查询用户支付历史"""
    result = await db.execute(
        select(Payment)
        .where(Payment.user_id == user.id)
        .order_by(Payment.created_at.desc())
        .limit(50)
    )
    payments = result.scalars().all()
    return [
        {
            "order_no": p.order_no,
            "amount": p.amount,
            "status": p.status,
            "payment_method": p.payment_method,
            "created_at": p.created_at,
            "paid_at": p.paid_at,
        }
        for p in payments
    ]


async def mock_recharge(
    amount: float,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """测试/内部模拟充值。

    该函数保留给自动化测试和本地调试直接调用，不注册为公开路由。
    """
    if amount <= 0:
        raise HTTPException(status_code=400, detail="充值金额必须大于 0")

    order_no = _generate_order_no("MOCK")
    payment = Payment(
        id=str(uuid.uuid4()),
        order_no=order_no,
        user_id=user.id,
        org_id=user.org_id,
        amount=float(amount),
        payment_method="mock",
        status="paid",
        paid_at=now_shanghai(),
    )
    db.add(payment)

    if user.org_id:
        org_result = await db.execute(
            select(Organization)
            .where(Organization.id == user.org_id)
            .with_for_update()
        )
        org = org_result.scalar_one_or_none()
        if org:
            org.balance += float(amount)
    else:
        user_result = await db.execute(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
        )
        locked_user = user_result.scalar_one_or_none()
        if locked_user:
            locked_user.balance += float(amount)

    record = RechargeRecord(
        id=str(uuid.uuid4()),
        user_id=user.id,
        org_id=user.org_id,
        payment_id=payment.id,
        amount=float(amount),
        type="payment",
        operator="mock",
        remark="Mock recharge",
    )
    db.add(record)

    from app.core.distribution import create_sales_recharge_event
    await create_sales_recharge_event(db, payment)
    from app.core.invitations import release_due_invite_rewards
    await release_due_invite_rewards(db, operator="payment_activity_release")
    await db.flush()

    return {
        "order_no": order_no,
        "amount": float(amount),
        "status": "paid",
        "payment_method": "mock",
    }


# =============================================
# 支付回调
# =============================================

@router.post("/wechat/notify")
async def wechat_notify(request: Request):
    """微信支付已禁用，拒绝所有回调。"""
    raise HTTPException(status_code=403, detail="微信支付已禁用")


@router.post("/alipay/notify")
async def alipay_notify(request: Request):
    """支付宝支付回调"""
    cfg = get_settings()
    if not cfg.ALIPAY_APP_ID:
        raise HTTPException(status_code=403, detail="支付宝未配置，拒绝回调")

    form = await request.form()
    params = {k: str(v) for k, v in dict(form).items()}

    alipay_public_key_pem = _get_alipay_public_key_pem()
    if not alipay_public_key_pem:
        logger.error("Alipay notify rejected: missing verification key material")
        return "fail"
    if not params.get("sign"):
        logger.warning("Alipay notify rejected: missing sign")
        return "fail"
    if not alipay_rsa2_verify(params, alipay_public_key_pem):
        logger.warning("Alipay notify rejected: signature verification failed")
        return "fail"

    if (params.get("app_id") or "").strip() != cfg.ALIPAY_APP_ID:
        logger.warning(
            "Alipay notify rejected: app_id mismatch, got=%s",
            params.get("app_id"),
        )
        return "fail"

    trade_status = (params.get("trade_status") or "").strip()
    if trade_status in ("TRADE_SUCCESS", "TRADE_FINISHED"):
        order_no = (params.get("out_trade_no") or "").strip()
        trade_no = (params.get("trade_no") or "").strip()
        notify_amount = _parse_amount_decimal(params.get("total_amount"))
        if not order_no or not trade_no or notify_amount is None:
            logger.warning(
                "Alipay notify rejected: missing order/trade/amount, order=%s trade=%s amount=%s",
                order_no,
                trade_no,
                params.get("total_amount"),
            )
            return "fail"

        async with async_session() as db:
            result = await db.execute(
                select(Payment).where(Payment.order_no == order_no)
            )
            payment = result.scalar_one_or_none()

        if not payment:
            logger.warning("Alipay notify rejected: payment not found, order=%s", order_no)
            return "fail"
        if payment.payment_method != "alipay":
            logger.warning(
                "Alipay notify rejected: payment method mismatch, order=%s method=%s",
                order_no,
                payment.payment_method,
            )
            return "fail"
        if _parse_amount_decimal(payment.amount) != notify_amount:
            logger.warning(
                "Alipay notify rejected: amount mismatch, order=%s local=%s notify=%s",
                order_no,
                payment.amount,
                params.get("total_amount"),
            )
            return "fail"

        await _handle_payment_success(order_no, trade_no)
    else:
        logger.info(
            "Ignored Alipay notify with non-success trade_status=%s order=%s",
            trade_status,
            params.get("out_trade_no"),
        )

    return "success"


@router.post("/alipay/refund-notify")
async def alipay_refund_notify(request: Request):
    """支付宝退款相关异步通知占位接口。

    当前主流程以同步退款 + 主动查询为准；若后续在支付宝侧订阅了退款/冲退通知，
    可通过该接口做状态补偿与对账。
    """
    cfg = get_settings()
    form = await request.form()
    params = {k: str(v) for k, v in dict(form).items()}

    alipay_public_key_pem = _get_alipay_public_key_pem()
    if not alipay_public_key_pem:
        logger.error("Alipay refund notify rejected: missing verification key material")
        return "fail"
    if not params.get("sign"):
        logger.warning("Alipay refund notify rejected: missing sign")
        return "fail"
    if not alipay_rsa2_verify(params, alipay_public_key_pem):
        logger.warning("Alipay refund notify rejected: signature verification failed")
        return "fail"
    if (params.get("app_id") or "").strip() != cfg.ALIPAY_APP_ID:
        logger.warning(
            "Alipay refund notify rejected: app_id mismatch, got=%s",
            params.get("app_id"),
        )
        return "fail"

    logger.info("Received Alipay refund notification: %s", params)
    return "success"


# =============================================
# 内部方法
# =============================================

async def _handle_payment_success(order_no: str, trade_no: str):
    """处理支付成功 - 更新订单状态并充值/激活订阅（使用 FOR UPDATE 防止双重充值）"""
    async with async_session() as db:
        # SELECT FOR UPDATE 锁定订单行，防止并发回调
        result = await db.execute(
            select(Payment).where(Payment.order_no == order_no).with_for_update()
        )
        payment = result.scalar_one_or_none()
        if not payment or payment.status == "paid":
            return  # 幂等：已支付则跳过

        payment.status = "paid"
        if trade_no:
            payment.trade_no = trade_no
        payment.paid_at = now_shanghai()

        # 订阅订单（order_no 以 SUB- 开头）：激活订阅，不充值余额
        if order_no.startswith("SUB-"):
            await _activate_subscription_on_payment(db, order_no, trade_no, payment)
        else:
            # 普通充值：原子更新余额（同样加行锁保证并发安全）
            if payment.org_id:
                org_result = await db.execute(
                    select(Organization)
                    .where(Organization.id == payment.org_id)
                    .with_for_update()
                )
                org = org_result.scalar_one_or_none()
                if org:
                    org.balance += payment.amount
            else:
                from app.models.user import User as UserModel
                user_result = await db.execute(
                    select(UserModel)
                    .where(UserModel.id == payment.user_id)
                    .with_for_update()
                )
                user = user_result.scalar_one_or_none()
                if user:
                    user.balance += payment.amount

            record = RechargeRecord(
                id=str(uuid.uuid4()),
                user_id=payment.user_id,
                org_id=payment.org_id,
                payment_id=payment.id,
                amount=payment.amount,
                type="payment",
            )
            db.add(record)
            from app.core.distribution import create_sales_recharge_event
            await create_sales_recharge_event(db, payment)
            from app.core.invitations import release_due_invite_rewards
            await release_due_invite_rewards(db, operator="payment_activity_release")

        await db.commit()
        logger.info(f"Payment success: order={order_no}, trade={trade_no}, amount={payment.amount}")


async def _activate_subscription_on_payment(db, order_no: str, trade_no: str, payment):
    """支付回调时激活订阅订单"""
    from app.models.subscription import SubscriptionOrder, SubscriptionPlan
    from app.core.subscription_service import activate_subscription

    sub_order_result = await db.execute(
        select(SubscriptionOrder)
        .where(SubscriptionOrder.order_no == order_no)
        .with_for_update()
    )
    sub_order = sub_order_result.scalar_one_or_none()
    if not sub_order or sub_order.status == "paid":
        return  # 幂等

    plan_result = await db.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.id == sub_order.plan_id)
    )
    plan = plan_result.scalar_one_or_none()
    if not plan:
        logger.error(f"Subscription plan not found for order {order_no}")
        return

    sub_order.status = "paid"
    if trade_no:
        sub_order.trade_no = trade_no
    sub_order.paid_at = now_shanghai()

    # 激活订阅
    from app.models.user import User as UserModel
    user_result = await db.execute(
        select(UserModel).where(UserModel.id == sub_order.user_id)
    )
    user = user_result.scalar_one_or_none()
    org_id = user.org_id if user else None

    sub = await activate_subscription(db, sub_order.user_id, plan, payment_id=payment.id, org_id=org_id)
    sub_order.subscription_id = sub.id
    from app.core.distribution import create_subscription_revenue_event
    await create_subscription_revenue_event(db, sub_order, deduct_non_commissionable=False)
    logger.info(f"Subscription activated via payment: order={order_no}, user={sub_order.user_id}, plan={plan.name}")


async def _create_wechat_native_order(order_no: str, amount: float) -> str:
    """微信支付已禁用。保留占位函数，防止误调用。"""
    raise HTTPException(status_code=403, detail="微信支付已禁用")


def _build_alipay_common_params(method: str) -> dict:
    """构建支付宝公共请求参数（含证书模式参数）"""
    cfg = get_settings()
    params = {
        "app_id": cfg.ALIPAY_APP_ID,
        "method": method,
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
    }
    # 证书模式：加入 app_cert_sn 和 alipay_root_cert_sn
    if cfg.ALIPAY_APP_CERT_PATH:
        app_cert_pem = _read_key_file(cfg.ALIPAY_APP_CERT_PATH)
        params["app_cert_sn"] = compute_app_cert_sn(app_cert_pem)
    if cfg.ALIPAY_ROOT_CERT_PATH:
        root_cert_pem = _read_key_file(cfg.ALIPAY_ROOT_CERT_PATH)
        params["alipay_root_cert_sn"] = compute_root_cert_sn(root_cert_pem)
    return params


def _get_alipay_gateway() -> str:
    """根据沙箱配置返回支付宝网关地址"""
    cfg = get_settings()
    if cfg.ALIPAY_SANDBOX:
        return "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
    return "https://openapi.alipay.com/gateway.do"


async def _create_alipay_page_pay(order_no: str, amount: float) -> str:
    """构建支付宝电脑网站支付URL，返回支付宝收银台跳转链接

    文档: https://opendocs.alipay.com/open/028r8t
    """
    cfg = get_settings()
    amount_text = _format_alipay_amount(amount)
    if not cfg.ALIPAY_APP_ID:
        return f"https://openapi.alipay.com/mock?order={order_no}&amount={amount_text}"

    from urllib.parse import urlencode

    gateway = _get_alipay_gateway()

    biz_content = {
        "out_trade_no": order_no,
        "total_amount": amount_text,
        "subject": f"OG大模型集市充值 {amount_text}元",
        "product_code": "FAST_INSTANT_TRADE_PAY",
    }

    params = _build_alipay_common_params("alipay.trade.page.pay")
    params["notify_url"] = cfg.ALIPAY_NOTIFY_URL
    if cfg.ALIPAY_RETURN_URL:
        params["return_url"] = cfg.ALIPAY_RETURN_URL
    params["biz_content"] = json.dumps(biz_content)

    private_key_pem = _read_key_file(cfg.ALIPAY_PRIVATE_KEY_PATH)
    params["sign"] = alipay_rsa2_sign(params, private_key_pem)

    return f"{gateway}?{urlencode(params)}"


async def _alipay_trade_query(order_no: str) -> str:
    """调用 alipay.trade.query 主动查单，返回 trade_status 字符串

    文档: https://opendocs.alipay.com/open/02ekfj
    """
    cfg = get_settings()
    if not cfg.ALIPAY_APP_ID:
        return ""

    import httpx

    gateway = _get_alipay_gateway()

    biz_content = {"out_trade_no": order_no}
    params = _build_alipay_common_params("alipay.trade.query")
    params["biz_content"] = json.dumps(biz_content)

    private_key_pem = _read_key_file(cfg.ALIPAY_PRIVATE_KEY_PATH)
    params["sign"] = alipay_rsa2_sign(params, private_key_pem)

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(gateway, params=params)
            resp.raise_for_status()
            resp_data = _parse_alipay_response(resp)
            result = resp_data.get("alipay_trade_query_response", {})
            if result.get("code") == "10000":
                return result.get("trade_status", "")
            return ""
    except Exception as e:
        logger.warning(f"Alipay trade query failed for {order_no}: {e}")
        return ""
