import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)


class AlertEvent(Base):
    """统一告警事件：承接规则、渠道、余额等告警来源。"""

    __tablename__ = "alert_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    event_key: Mapped[str] = mapped_column(String(240), nullable=False, unique=True, index=True)
    source_type: Mapped[str] = mapped_column(String(30), default="system", index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    level: Mapped[str] = mapped_column(String(20), default="warning", index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)

    title: Mapped[str] = mapped_column(String(240), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    resource_type: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    resource_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    resource_name: Mapped[str | None] = mapped_column(String(200), nullable=True)

    rule_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    metric: Mapped[str | None] = mapped_column(String(50), nullable=True)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    trigger_count: Mapped[int] = mapped_column(Integer, default=1)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    first_triggered_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai, index=True)
    last_triggered_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai, onupdate=_now_shanghai)


class AlertNotification(Base):
    """告警通知发送记录。"""

    __tablename__ = "alert_notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    alert_event_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    dedup_key: Mapped[str | None] = mapped_column(String(240), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    channel_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai, index=True)
