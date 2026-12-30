import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import now_shanghai
from app.database import Base


class DistributionSource(Base):
    """推广来源：内部销售或外部合作渠道。"""

    __tablename__ = "distribution_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    type: Mapped[str] = mapped_column(String(30), nullable=False, index=True, comment="sales_rep/partner_channel")
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    contact_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(100), nullable=True)
    owner_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    commission_rate: Mapped[float | None] = mapped_column(Float, nullable=True, comment="外部渠道分成比例 0-1")
    payout_recipient_type: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="company/individual/other")
    payout_recipient_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payout_account_type: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="bank/alipay/wechat/other")
    payout_bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payout_account_no: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payout_tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payout_identity_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    payout_identity_no: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payout_identity_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    invoice_required: Mapped[bool] = mapped_column(Boolean, default=False)
    payout_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, comment="active/inactive")
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, onupdate=now_shanghai)

    codes = relationship("DistributionCode", back_populates="source", cascade="all, delete-orphan")
    owner = relationship("User", foreign_keys=[owner_user_id])


class DistributionUserRole(Base):
    """分销域角色绑定。平台角色仍由 users.role 承载。"""

    __tablename__ = "distribution_user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_code", "source_id", name="uq_distribution_user_role_scope"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_code: Mapped[str] = mapped_column(String(40), nullable=False, index=True, comment="channel_admin/channel_owner/sales_rep")
    source_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_sources.id", ondelete="CASCADE"), nullable=True, index=True)
    source_type: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, comment="active/inactive")
    created_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, onupdate=now_shanghai)

    source = relationship("DistributionSource")
    user = relationship("User")


class DistributionCode(Base):
    """公开推广码。"""

    __tablename__ = "distribution_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("distribution_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ref_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, comment="active/inactive")
    landing_path: Mapped[str] = mapped_column(String(200), default="/#/login?mode=register")
    created_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    source = relationship("DistributionSource", back_populates="codes")


class UserAttribution(Base):
    """用户当前归因快照。每个用户最多一条。"""

    __tablename__ = "user_attributions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    current_source_id: Mapped[str] = mapped_column(String(36), ForeignKey("distribution_sources.id"), nullable=False, index=True)
    current_code_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_codes.id"), nullable=True)
    first_source_id: Mapped[str] = mapped_column(String(36), ForeignKey("distribution_sources.id"), nullable=False)
    first_code_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_codes.id"), nullable=True)
    bound_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    current_effective_from: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    bind_type: Mapped[str] = mapped_column(String(30), default="auto_register")
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, onupdate=now_shanghai)


class UserAttributionHistory(Base):
    """归因变更历史。"""

    __tablename__ = "user_attribution_histories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    old_source_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_sources.id"), nullable=True)
    old_code_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_codes.id"), nullable=True)
    new_source_id: Mapped[str] = mapped_column(String(36), ForeignKey("distribution_sources.id"), nullable=False, index=True)
    new_code_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_codes.id"), nullable=True)
    change_type: Mapped[str] = mapped_column(String(30), nullable=False, comment="auto_register/manual_bind/manual_rebind")
    effective_from: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    operator: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)


class UserNonCommissionableCredit(Base):
    """不可分成额度池，用于排除体验金、赠送和补偿额度。"""

    __tablename__ = "user_non_commissionable_credits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    amount_total: Mapped[float] = mapped_column(Float, nullable=False)
    amount_remaining: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, comment="experience_gift/manual_gift/compensation/invite_reward")
    source_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)


class DistributionRevenueEvent(Base):
    """分销收入事件，保存归因和分成比例快照。"""

    __tablename__ = "distribution_revenue_events"
    __table_args__ = (
        UniqueConstraint("business_table", "business_id", "event_type", name="uq_distribution_revenue_business_event"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("distribution_sources.id"), nullable=False, index=True)
    code_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_codes.id"), nullable=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    business_table: Mapped[str] = mapped_column(String(60), nullable=False)
    business_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    reference_no: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    gross_amount: Mapped[float] = mapped_column(Float, default=0.0)
    excluded_amount: Mapped[float] = mapped_column(Float, default=0.0)
    commissionable_amount: Mapped[float] = mapped_column(Float, default=0.0)
    source_type_snapshot: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    source_commission_rate_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    model_commission_cap_rate_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    runtime_margin_rate_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    commission_rate_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    commission_amount_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    settlement_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_settlements.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, comment="active/reversed/void")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)


class DistributionSettlement(Base):
    """外部渠道月度结算单。"""

    __tablename__ = "distribution_settlements"
    __table_args__ = (
        Index(
            "uq_distribution_settlement_source_period_open",
            "source_id",
            "period",
            unique=True,
            postgresql_where=text("status <> 'void'"),
            sqlite_where=text("status != 'void'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_id: Mapped[str] = mapped_column(String(36), ForeignKey("distribution_sources.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    revenue_amount: Mapped[float] = mapped_column(Float, default=0.0)
    commission_rate: Mapped[float] = mapped_column(Float, default=0.0)
    commission_amount: Mapped[float] = mapped_column(Float, default=0.0)
    adjustment_amount: Mapped[float] = mapped_column(Float, default=0.0)
    final_amount: Mapped[float] = mapped_column(Float, default=0.0)
    carry_in_amount: Mapped[float] = mapped_column(Float, default=0.0)
    carry_out_amount: Mapped[float] = mapped_column(Float, default=0.0)
    payable_amount: Mapped[float] = mapped_column(Float, default=0.0)
    minimum_payout_amount: Mapped[float] = mapped_column(Float, default=100.0)
    carried_from_settlement_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_settlements.id"), nullable=True, index=True)
    carried_to_settlement_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("distribution_settlements.id"), nullable=True, index=True)
    tax_withholding_amount: Mapped[float] = mapped_column(Float, default=0.0)
    suggested_tax_amount: Mapped[float] = mapped_column(Float, default=0.0)
    tax_policy: Mapped[str | None] = mapped_column(String(30), nullable=True)
    tax_status: Mapped[str] = mapped_column(String(20), default="pending")
    tax_confirmed_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tax_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actual_paid_amount: Mapped[float] = mapped_column(Float, default=0.0)
    payment_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    payment_reference_no: Mapped[str | None] = mapped_column(String(120), nullable=True)
    payment_remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    invoice_status: Mapped[str] = mapped_column(String(20), default="pending")
    invoice_no: Mapped[str | None] = mapped_column(String(120), nullable=True)
    invoice_remark: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    generated_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    paid_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)

    lines = relationship("DistributionSettlementLine", back_populates="settlement", cascade="all, delete-orphan")
    attachments = relationship("DistributionSettlementAttachment", back_populates="settlement", cascade="all, delete-orphan")


class DistributionSettlementLine(Base):
    """结算单明细快照。"""

    __tablename__ = "distribution_settlement_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    settlement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("distribution_settlements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    revenue_event_id: Mapped[str] = mapped_column(String(36), ForeignKey("distribution_revenue_events.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    reference_no: Mapped[str | None] = mapped_column(String(120), nullable=True)
    commissionable_amount: Mapped[float] = mapped_column(Float, default=0.0)
    commission_rate: Mapped[float] = mapped_column(Float, default=0.0)
    commission_amount: Mapped[float] = mapped_column(Float, default=0.0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)

    settlement = relationship("DistributionSettlement", back_populates="lines")


class DistributionSettlementAttachment(Base):
    """结算单付款凭证、发票和归档附件。"""

    __tablename__ = "distribution_settlement_attachments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    settlement_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("distribution_settlements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attachment_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True, comment="payment_voucher/invoice/other")
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    remark: Mapped[str | None] = mapped_column(Text, nullable=True)

    settlement = relationship("DistributionSettlement", back_populates="attachments")
