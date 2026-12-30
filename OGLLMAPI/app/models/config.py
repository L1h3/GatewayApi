import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, Float, Integer, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class SystemConfig(Base):
    """系统全局配置 (key-value)"""
    __tablename__ = "system_configs"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai, onupdate=_now_shanghai)


class AuditLog(Base):
    """管理员操作审计日志"""
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False)
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True,
                                        comment="create_channel/delete_org/recharge/toggle_user/update_settings...")
    target_type: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="channel/org/user/model/settings")
    target_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    target_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True, comment="JSON格式的变更详情")
    ip: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai, index=True)


class AlertRule(Base):
    """自定义告警规则"""
    __tablename__ = "alert_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False, comment="规则名称")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用")

    # 指标: error_rate, latency_avg, ttft_avg, request_count, balance
    metric: Mapped[str] = mapped_column(String(50), nullable=False, comment="监控指标")
    # 运算符: gt, lt, gte, lte, eq
    operator: Mapped[str] = mapped_column(String(10), nullable=False, comment="比较运算符")
    threshold: Mapped[float] = mapped_column(Float, nullable=False, comment="阈值")
    window_minutes: Mapped[int] = mapped_column(Integer, default=5, comment="评估时间窗口(分钟)")

    # 可选的限定范围
    channel_id: Mapped[str | None] = mapped_column(String(36), nullable=True, comment="限定渠道ID")
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="限定模型名")

    # 可选的自定义 webhook
    webhook_url: Mapped[str | None] = mapped_column(Text, nullable=True, comment="自定义Webhook URL(覆盖系统默认)")

    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="上次触发时间")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now_shanghai)
