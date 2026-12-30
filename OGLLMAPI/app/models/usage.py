import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Float, Integer, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class UsageLog(Base):
    """使用记录/请求日志"""
    __tablename__ = "usage_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    request_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True, comment="请求唯一ID")
    api_key_id: Mapped[str] = mapped_column(String(36), ForeignKey("api_keys.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    org_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id"), nullable=True, index=True)
    channel_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)

    model: Mapped[str] = mapped_column(String(100), nullable=False, comment="请求模型名")
    upstream_model: Mapped[str] = mapped_column(String(100), nullable=False, comment="实际上游模型名")
    request_type: Mapped[str] = mapped_column(String(30), default="chat", comment="chat/embedding/image/audio")

    # Token 统计
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)

    # 费用
    cost: Mapped[float] = mapped_column(Float, default=0.0, comment="上游成本(¥)")
    charge: Mapped[float] = mapped_column(Float, default=0.0, comment="用户计费(元)")
    charge_source: Mapped[str] = mapped_column(String(20), default="balance", comment="扣费来源: balance/subscription/free")

    # 请求状态
    status: Mapped[str] = mapped_column(String(20), default="success", comment="success/error/timeout")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, comment="请求延迟(毫秒)")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 缓存 Token（Claude/OpenAI 缓存优惠）
    cache_creation_tokens: Mapped[int] = mapped_column(Integer, default=0, comment="缓存创建 Token 数")
    cache_read_tokens: Mapped[int] = mapped_column(Integer, default=0, comment="缓存读取 Token 数")
    billed_requests: Mapped[int] = mapped_column(Integer, default=0, comment="计费请求次数快照")
    billed_seconds: Mapped[int] = mapped_column(Integer, default=0, comment="计费秒数快照")

    # 计费单位
    billing_unit: Mapped[str] = mapped_column(String(20), default="token", comment="计费单位: token/request/second")
    pricing_mode_snapshot: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="计价模式快照")
    markup_ratio_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True, comment="倍率快照")

    # 渠道成本价快照
    cost_input_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_output_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_cache_creation_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_cache_read_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_per_request_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_per_second_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 官方参考价快照
    cap_input_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cap_output_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cap_cache_creation_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cap_cache_read_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cap_per_request_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    cap_per_second_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 用户最终售价快照
    sale_input_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    sale_output_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    sale_cache_creation_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    sale_cache_read_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    sale_per_request_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    sale_per_second_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)

    # 流式
    is_stream: Mapped[bool] = mapped_column(default=False)

    # 请求/响应体记录 (Feature 1)
    request_body: Mapped[str | None] = mapped_column(Text, nullable=True, comment="请求JSON体")
    response_body: Mapped[str | None] = mapped_column(Text, nullable=True, comment="响应JSON体(截断至10000字符)")

    # TTFT - Time to First Token (Feature 3)
    ttft_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="首Token延迟(毫秒)")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), index=True)
