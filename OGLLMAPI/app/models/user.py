import uuid
from datetime import datetime
from sqlalchemy import String, Float, Boolean, DateTime, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from zoneinfo import ZoneInfo


def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)


class User(Base):
    """用户模型"""
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, default=lambda: f"user-{uuid.uuid4()}@local.invalid")
    hashed_password: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="user", comment="super_admin/org_admin/user")
    distribution_role: Mapped[str | None] = mapped_column(String(40), nullable=True, comment="分销身份: sales_rep/channel_owner/channel_admin")
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True)
    balance: Mapped[float] = mapped_column(Float, default=0.0, comment="个人余额(无组织的外部用户)")
    group: Mapped[str] = mapped_column("user_group", String(50), default="free", comment="用户组: free/basic/pro/enterprise/unlimited")
    model_allow_extra: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="组织基线外额外开放的模型ID列表")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    session_nonce: Mapped[str] = mapped_column(String(36), default=lambda: str(uuid.uuid4()), nullable=False, comment="单会话登录标识")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), onupdate=lambda: _now_shanghai())

    organization = relationship("Organization", back_populates="users")
    api_keys = relationship("ApiKey", back_populates="user")
