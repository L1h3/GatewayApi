"""订阅计费系统模型

支持套餐计划、用户订阅、额度周期重置、自动续期。
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Float, Integer, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class SubscriptionPlan(Base):
    """订阅套餐计划"""
    __tablename__ = "subscription_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="套餐名称")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 价格
    price: Mapped[float] = mapped_column(Float, nullable=False, comment="套餐价格(元)")
    original_price: Mapped[float | None] = mapped_column(Float, nullable=True, comment="原价(用于展示划线价)")

    # 周期: daily/weekly/monthly/quarterly/yearly/custom
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly", comment="计费周期")
    cycle_days: Mapped[int] = mapped_column(Integer, default=30, comment="周期天数(custom时使用)")

    # 额度
    quota_tokens: Mapped[int] = mapped_column(Integer, default=0, comment="每周期 token 额度, 0=无限")
    quota_requests: Mapped[int] = mapped_column(Integer, default=0, comment="每周期请求次数额度, 0=无限")
    quota_amount: Mapped[float] = mapped_column(Float, default=0.0, comment="每周期金额额度(元), 0=无限")

    # 用户组: 购买后自动升级到该组
    user_group: Mapped[str] = mapped_column(String(50), default="basic", comment="用户组: free/basic/pro/enterprise")

    # 模型访问权限
    allowed_models: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="可访问模型列表, null=全部")

    # RPM 限额
    rate_limit: Mapped[int] = mapped_column(Integer, default=60, comment="RPM 限制")

    # 排序与状态
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), onupdate=lambda: _now_shanghai())

    subscriptions = relationship("UserSubscription", back_populates="plan")


class UserSubscription(Base):
    """用户订阅记录"""
    __tablename__ = "user_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("subscription_plans.id"), nullable=False)

    # 状态: active/expired/cancelled/paused
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)

    # 当前周期
    current_period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # 额度使用(当前周期)
    used_tokens: Mapped[int] = mapped_column(Integer, default=0)
    used_requests: Mapped[int] = mapped_column(Integer, default=0)
    used_amount: Mapped[float] = mapped_column(Float, default=0.0)

    # 自动续期
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True)

    # 支付来源
    payment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    plan = relationship("SubscriptionPlan", back_populates="subscriptions")


class SubscriptionOrder(Base):
    """订阅订单(购买/续费)"""
    __tablename__ = "subscription_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(String(36), ForeignKey("subscription_plans.id"), nullable=False)
    subscription_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("user_subscriptions.id"), nullable=True)

    # 金额
    amount: Mapped[float] = mapped_column(Float, nullable=False)

    # 类型: new/renew/upgrade
    order_type: Mapped[str] = mapped_column(String(20), default="new")

    # 状态: pending/paid/failed/refunded
    status: Mapped[str] = mapped_column(String(20), default="pending")

    payment_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    trade_no: Mapped[str | None] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
