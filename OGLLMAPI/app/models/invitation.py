import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import now_shanghai
from app.database import Base


class UserInviteCode(Base):
    """普通用户裂变邀请码，独立于销售/渠道推广码。"""

    __tablename__ = "user_invite_codes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    invite_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True, comment="active/inactive")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, onupdate=now_shanghai)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user = relationship("User")


class UserInviteRelation(Base):
    """邀请关系。一个被邀请用户只能被一个邀请码首次邀请。"""

    __tablename__ = "user_invite_relations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    inviter_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    invitee_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    invite_code_id: Mapped[str] = mapped_column(String(36), ForeignKey("user_invite_codes.id"), nullable=False, index=True)
    invite_code_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="valid", index=True, comment="valid/invalid/revoked")
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)
    device_fingerprint_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    email_domain: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    risk_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="normal", index=True, comment="normal/suspicious/high")
    risk_reasons: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)

    inviter = relationship("User", foreign_keys=[inviter_user_id])
    invitee = relationship("User", foreign_keys=[invitee_user_id])
    invite_code = relationship("UserInviteCode")


class UserInviteReward(Base):
    """邀请注册奖励。金额保存快照，撤销时写反向余额流水。"""

    __tablename__ = "user_invite_rewards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    relation_id: Mapped[str] = mapped_column(String(36), ForeignKey("user_invite_relations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    inviter_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    invitee_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    trigger_type: Mapped[str] = mapped_column(String(40), default="register_success", index=True)
    amount_snapshot: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="applied", index=True, comment="applied/pending/blocked/revoked")
    balance_adjustment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("balance_adjustments.id"), nullable=True)
    revoke_adjustment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("balance_adjustments.id"), nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    available_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    release_condition: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True, comment="time_only/usage_or_recharge")
    blocked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)

    relation = relationship("UserInviteRelation")
    inviter = relationship("User", foreign_keys=[inviter_user_id])
    invitee = relationship("User", foreign_keys=[invitee_user_id])
