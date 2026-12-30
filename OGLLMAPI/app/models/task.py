"""异步任务模型 — 支持 Midjourney、视频生成等长耗时任务"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class AsyncTask(Base):
    """异步任务记录"""
    __tablename__ = "async_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    task_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True,
                                           comment="video/image/midjourney/image_edit/batch")
    # 关联
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    api_key_id: Mapped[str] = mapped_column(String(36), ForeignKey("api_keys.id"), nullable=False)
    channel_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    channel_cost_log_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("channel_cost_logs.id"), nullable=True)

    # 状态: pending/running/success/failed/cancelled
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, comment="进度百分比 0-100")

    # 请求与结果
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    request_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_data: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="任务结果 JSON")
    result_url: Mapped[str | None] = mapped_column(Text, nullable=True, comment="结果文件 URL")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 来源任务(remix/variation)
    parent_task_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("async_tasks.id"), nullable=True)
    action: Mapped[str | None] = mapped_column(String(50), nullable=True, comment="imagine/upscale/variation/reroll")

    # Midjourney 专用
    mj_task_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True, comment="MJ 代理任务 ID")
    mj_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 视频模型
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="模型名")
    upstream_task_id: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True, comment="上游任务 ID")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, comment="输入 Token 数")
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, comment="输出 Token 数")

    # 计费
    cost: Mapped[float] = mapped_column(Float, default=0.0)
    charge: Mapped[float] = mapped_column(Float, default=0.0)

    # 轮询状态
    poll_failures: Mapped[int] = mapped_column(Integer, default=0, comment="连续轮询失败次数")
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="最后轮询时间")
    last_poll_error: Mapped[str | None] = mapped_column(Text, nullable=True, comment="最后轮询错误")
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="退款完成时间")
    refund_amount: Mapped[float] = mapped_column(Float, default=0.0, comment="已退款金额")

    # 时间
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # 幂等键
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
