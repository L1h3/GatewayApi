import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Float, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class Payment(Base):
    """支付订单"""
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True)

    amount: Mapped[float] = mapped_column(Float, nullable=False, comment="支付金额(元)")
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False, comment="wechat/alipay")
    status: Mapped[str] = mapped_column(String(20), default="pending", comment="pending/paid/failed/refunded")
    refund_status: Mapped[str] = mapped_column(String(20), default="none", comment="none/processing/success/failed/unknown")
    refund_amount: Mapped[float] = mapped_column(Float, default=0.0, comment="累计退款金额(元)")
    refund_reason: Mapped[str | None] = mapped_column(Text, nullable=True, comment="退款原因")
    refund_request_no: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, comment="商户退款请求号")
    refund_operator: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="退款操作人")
    refund_response: Mapped[str | None] = mapped_column(Text, nullable=True, comment="退款渠道响应原文")
    qr_code_url: Mapped[str | None] = mapped_column(Text, nullable=True, comment="支付二维码URL")
    trade_no: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True, comment="第三方交易号")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RechargeRecord(Base):
    """充值记录"""
    __tablename__ = "recharge_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True)
    payment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("payments.id"), nullable=True)

    amount: Mapped[float] = mapped_column(Float, nullable=False, comment="充值金额")
    type: Mapped[str] = mapped_column(String(20), default="payment", comment="payment=在线支付, manual=手动充值")
    operator: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="操作人(手动充值时)")
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
