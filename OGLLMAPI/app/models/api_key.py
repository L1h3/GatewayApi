import uuid
import secrets
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime, Float, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



def generate_api_key() -> str:
    return "sk-og-" + secrets.token_hex(24)


class ApiKey(Base):
    """API密钥模型"""
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="密钥名称/备注")
    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, default=generate_api_key, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True)

    # 权限控制
    allowed_models: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="允许的模型列表,null=全部")
    allowed_ips: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="IP白名单,null=不限制")
    rate_limit: Mapped[int] = mapped_column(default=20, comment="每分钟请求数限制")
    quota: Mapped[float] = mapped_column(Float, default=-1, comment="密钥额度,-1为跟随组织/无限")
    used_amount: Mapped[float] = mapped_column(Float, default=0.0, comment="已使用金额")
    charge_mode: Mapped[str] = mapped_column(String(20), default="auto", comment="计费模式: auto/balance/free")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="过期时间")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user = relationship("User", back_populates="api_keys")
    organization = relationship("Organization", back_populates="api_keys")
