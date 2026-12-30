import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime, Float, Integer, Text, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class Channel(Base):
    """上游渠道配置 - 每个渠道代表一个API供应商/账号"""
    __tablename__ = "channels"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False, comment="渠道名称")
    provider: Mapped[str] = mapped_column(String(50), nullable=False, comment="供应商: openai/anthropic/google/deepseek/azure/zhipu/qwen/custom")
    base_url: Mapped[str] = mapped_column(String(500), nullable=False, comment="API基础URL")
    api_key: Mapped[str] = mapped_column(Text, nullable=False, comment="上游API密钥")

    # 分组与标签
    group: Mapped[str | None] = mapped_column("channel_group", String(50), nullable=True, comment="渠道分组: 国内/海外/备用等")
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="灵活标签列表")

    # 路由控制
    priority: Mapped[int] = mapped_column(Integer, default=0, comment="优先级,数值越大越优先")
    weight: Mapped[int] = mapped_column(Integer, default=1, comment="同优先级下的权重")

    # 状态与健康检查
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="active", comment="active/degraded/down")
    health_check_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    last_health_check: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, comment="连续失败次数")
    max_failures: Mapped[int] = mapped_column(Integer, default=3, comment="最大失败次数后标记为down")

    # 限制
    rate_limit: Mapped[int] = mapped_column(Integer, default=0, comment="渠道RPM限制,0=无限")
    daily_limit: Mapped[int] = mapped_column(Integer, default=0, comment="每日请求限制,0=无限")
    balance: Mapped[float | None] = mapped_column(Float, nullable=True, comment="渠道余额(手动维护)")
    balance_account_type: Mapped[str] = mapped_column(String(20), default="third_party", comment="third_party/self_hosted")
    balance_monitoring_mode: Mapped[str] = mapped_column(String(20), default="disabled", comment="disabled/manual/api_sync")
    balance_unit: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="余额实际单位：CNY/USD/积分等")
    balance_sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=1800, comment="官方余额同步间隔秒数")
    balance_last_sync_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="最近一次余额同步尝试时间")
    balance_sync_error: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="最近一次余额同步失败原因")
    balance_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="上游余额明细，如 Vidu 的付费/测试积分")
    reported_balance: Mapped[float | None] = mapped_column(Float, nullable=True, comment="官方余额(手工或接口同步)")
    reported_balance_currency: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="官方余额币种")
    reported_balance_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="官方余额更新时间")
    reported_balance_source: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="官方余额来源 manual/api_sync")
    estimated_balance: Mapped[float | None] = mapped_column(Float, nullable=True, comment="系统估算余额")
    estimated_balance_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="估算余额更新时间")
    balance_freshness_status: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="fresh/stale/expired/unknown")
    balance_status: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="normal/low/exhausted/unknown")
    low_balance_threshold: Mapped[float | None] = mapped_column(Float, nullable=True, comment="低余额阈值")
    critical_balance_threshold: Mapped[float | None] = mapped_column(Float, nullable=True, comment="历史兼容字段，已不参与余额判断")
    balance_check_enabled: Mapped[bool] = mapped_column(Boolean, default=False, comment="历史兼容字段，由余额监控方式自动决定")
    auto_disable_on_exhausted: Mapped[bool] = mapped_column(Boolean, default=False, comment="历史兼容字段；余额耗尽只跳过路由，不永久停用")

    # 并发与超时
    max_concurrency: Mapped[int] = mapped_column(Integer, default=0, comment="最大并发数,0=无限")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=30, comment="请求超时秒数")

    # 自动禁用/恢复策略
    error_rate_threshold: Mapped[float] = mapped_column(Float, default=0.5, comment="错误率阈值,超过则自动禁用")
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=300, comment="自动禁用后冷却时间(秒)")
    auto_disabled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="自动禁用时间")

    # 模型自动同步
    # 是否已明确确认该渠道提供可用的 OpenAI 兼容 GET /v1/models 目录。
    # 该能力与“自建资源/第三方付费账户”的余额属性完全独立。
    model_catalog_enabled: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用上游模型目录（GET /v1/models）")
    auto_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否开启自动同步上游模型列表")
    sync_interval_seconds: Mapped[int] = mapped_column(Integer, default=3600, comment="同步间隔(秒),默认1小时")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="上次同步时间")
    sync_status: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="上次同步结果摘要")
    sync_remove_stale: Mapped[bool] = mapped_column(Boolean, default=False, comment="同步时是否禁用上游已下线的模型")

    # 价格自动同步（从上游 /api/pricing 拉取）
    pricing_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否开启价格自动同步")
    last_pricing_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="上次价格同步时间")
    pricing_sync_status: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="上次价格同步结果")

    # 额外配置
    extra_config: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="额外配置如azure deployment等")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), onupdate=lambda: _now_shanghai())

    models = relationship("ChannelModel", back_populates="channel", cascade="all, delete-orphan")


class ChannelModel(Base):
    """渠道支持的模型映射（也可表示一个可售的渠道 SKU）。

    ``upstream_model`` 永远是提交给供应商的真实模型 ID；``model_name`` 可以
    是内部 SKU 名称。一个上游模型可以因此派生出多个固定规格，例如
    ``viduq3-pro-text2video-540p`` 与 ``viduq3-pro-text2video-720p``。
    ``public_model_key`` 仅用于智能发现时建议将不同渠道 SKU 归入同一个
    对外模型，不参与请求转发、计费或运行时路由。
    """
    __tablename__ = "channel_models"
    # 多实例并发同步曾是重复行的来源；三列组合唯一（upstream_model 不单独
    # 唯一，是为了保留同一上游模型派生多个 SKU 规格的能力）。
    __table_args__ = (
        UniqueConstraint("channel_id", "upstream_model", "model_name", name="uq_channel_models_channel_upstream_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    channel_id: Mapped[str] = mapped_column(String(36), ForeignKey("channels.id", ondelete="CASCADE"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False, comment="渠道 SKU 名称", index=True)
    upstream_model: Mapped[str] = mapped_column(String(100), nullable=False, comment="上游实际模型名")
    public_model_key: Mapped[str | None] = mapped_column(String(100), nullable=True, comment="智能发现建议发布模型名（可选）")

    # 渠道实际成本。pricing_mode 决定下列哪一组字段生效。
    pricing_mode: Mapped[str] = mapped_column(String(20), default="token", comment="token/request/second")
    input_price: Mapped[float] = mapped_column(Float, default=0.0, comment="输入价格 ¥/1M tokens")
    output_price: Mapped[float] = mapped_column(Float, default=0.0, comment="输出价格 ¥/1M tokens")
    # 只有上游明确返回/计费缓存 token 时才填写这两项。0 表示尚未录入精确价格，
    # 结算链路会保留历史比例回退，避免旧渠道配置失效。
    cache_creation_price: Mapped[float] = mapped_column(Float, default=0.0, comment="缓存创建成本 ¥/1M tokens")
    cache_read_price: Mapped[float] = mapped_column(Float, default=0.0, comment="缓存命中成本 ¥/1M tokens")
    price_per_request: Mapped[float] = mapped_column(Float, default=0.0, comment="按次计费上游成本 ¥/次（视频/图像等），0=按token计费")
    price_per_second: Mapped[float] = mapped_column(Float, default=0.0, comment="按秒计费上游成本 ¥/秒")
    price_source: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="价格来源: synced=自动同步 / manual=手动设置")
    endpoint_type: Mapped[str | None] = mapped_column(String(40), nullable=True, comment="调用端点类型")
    protocol_profile: Mapped[str | None] = mapped_column(String(60), nullable=True, comment="协议配置档案")
    test_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="模型探活请求模板")

    # 渠道 SKU 配置。固定参数由服务端写入上游请求；allowed_parameters 是
    # 用户可传参数的约束，例如 {"duration": {"min": 1, "max": 16, "step": 1, "default": 5}}。
    # 这两个字段不保存任意请求转换逻辑，只表达已由调用档案支持的安全参数。
    fixed_parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="SKU 固定上游参数")
    allowed_parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="SKU 用户可传参数约束")

    # 故障切换优先级: 数值越小越优先尝试, 0=最高优先
    fallback_priority: Mapped[int] = mapped_column(Integer, default=0, comment="故障切换顺序,越小越优先")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # 上游模型目录可用性：只影响当前渠道模型映射，不会删除数据或影响其他渠道。
    # availability_tracking=False 表示该模型由管理员手工维护，不参与通用 /v1/models 缺失判定。
    availability_tracking: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否参与上游模型目录可用性跟踪")
    availability_status: Mapped[str] = mapped_column(String(20), default="manual", comment="manual/active/suspect/isolated")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="最近一次在上游目录中发现的时间")
    missing_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="首次未在上游目录中发现的时间")
    missing_sync_count: Mapped[int] = mapped_column(Integer, default=0, comment="连续成功同步缺失次数")
    availability_reason: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="目录状态说明")

    # 检测状态（持久化，任意入口检测后全局可见）
    test_status: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="ok/error/None=未检测")
    test_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="检测延迟(毫秒)")
    test_error: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="检测失败原因")
    tested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="上次检测时间")

    channel = relationship("Channel", back_populates="models")


class ModelAlias(Base):
    """全局模型别名 - 将公开名称映射到实际模型名"""
    __tablename__ = "model_aliases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    alias: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, comment="公开别名")
    target_model: Mapped[str] = mapped_column(String(100), nullable=False, comment="实际模型名")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
