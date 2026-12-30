import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Float, Integer, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo
import app.models.published_model  # noqa: F401 - ensure FK tables are registered for create_all()

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class ChannelCostLog(Base):
    __tablename__ = "channel_cost_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("channels.id", ondelete="SET NULL"), nullable=True, index=True)
    provider_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("model_providers.id"), nullable=True, index=True)
    published_model_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("published_models.id"), nullable=True, index=True)

    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("async_tasks.id"), nullable=True, index=True)
    api_key_id: Mapped[str] = mapped_column(String(36), ForeignKey("api_keys.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True, index=True)

    upstream_model: Mapped[str] = mapped_column(String(100), nullable=False)
    request_type: Mapped[str] = mapped_column(String(30), default="chat")
    billing_unit: Mapped[str] = mapped_column(String(20), default="token")
    cost_amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(20), default="CNY")

    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_creation_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0)
    billed_requests: Mapped[int] = mapped_column(Integer, default=0)
    billed_seconds: Mapped[int] = mapped_column(Integer, default=0)

    status: Mapped[str] = mapped_column(String(20), default="confirmed", comment="estimated/confirmed/reversed/failed")
    source: Mapped[str] = mapped_column(String(30), default="runtime")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), index=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
