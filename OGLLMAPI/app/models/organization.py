import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Float, Boolean, DateTime, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class Organization(Base):
    """组织/子公司模型"""
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, comment="组织名称")
    type: Mapped[str] = mapped_column(String(20), nullable=False, default="internal", comment="internal=企业内部, external=外部客户")
    balance: Mapped[float] = mapped_column(Float, default=0.0, comment="账户余额(元)")
    quota: Mapped[float] = mapped_column(Float, default=-1, comment="额度上限,-1为无限")
    rate_limit: Mapped[int] = mapped_column(default=300, comment="每分钟请求数限制")
    model_policy: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="组织模型可见性策略 {mode: all|custom, allowed_model_ids: []}")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), onupdate=lambda: _now_shanghai())

    users = relationship("User", back_populates="organization")
    api_keys = relationship("ApiKey", back_populates="organization")
