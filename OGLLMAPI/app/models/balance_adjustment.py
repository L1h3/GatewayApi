import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class BalanceAdjustment(Base):
    """余额变动流水：记录预扣、结算、退款与人工调整。"""
    __tablename__ = "balance_adjustments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True, index=True)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True, index=True)
    api_key_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("api_keys.id"), nullable=True, index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("async_tasks.id"), nullable=True, index=True)

    adjustment_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        comment="pre_consume/settle_charge/settle_refund/refund/manual/invite_reward/invite_reward_revoke",
    )
    direction: Mapped[str] = mapped_column(String(10), nullable=False, comment="debit/credit")
    amount: Mapped[float] = mapped_column(Float, nullable=False, comment="变动金额，正数")
    balance_before: Mapped[float | None] = mapped_column(Float, nullable=True)
    balance_after: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="applied", comment="applied/failed")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(30), nullable=True, comment="runtime/manual/system")
    operator: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="system/admin username")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), index=True)
