"""对外发布模型 & 模型-渠道映射

PublishedModel: 定义对外发布的模型（名称、价格、分类、上下架）
ModelProvider:  将发布模型绑定到具体渠道（上游模型名、优先级）
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Boolean, DateTime, Float, Integer, Text, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)


def _as_shanghai_naive(value: datetime | None = None) -> datetime:
    if value is None:
        return _now_shanghai()
    if value.tzinfo is not None:
        return value.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
    return value



class PublishedModel(Base):
    """对外发布的模型定义 — 统一管理模型名称、定价、上下架"""
    __tablename__ = "published_models"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    model_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True,
                                          comment="对外模型标识，如 gpt-4o")
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True, comment="展示名称")
    description: Mapped[str | None] = mapped_column(Text, nullable=True, comment="模型描述")
    example_prompt: Mapped[str | None] = mapped_column(Text, nullable=True, comment="示例提示词")
    example_assets: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="示例素材列表")
    category: Mapped[str] = mapped_column(String(20), default="chat",
                                          comment="分类: chat/embedding/image/audio")

    # 统一定价 (¥ per 1M tokens)
    input_price: Mapped[float] = mapped_column(Float, default=0.0, comment="输入价格 ¥/1M tokens")
    output_price: Mapped[float] = mapped_column(Float, default=0.0, comment="输出价格 ¥/1M tokens")
    price_per_request: Mapped[float] = mapped_column(Float, default=0.0, comment="按次计费上游成本 ¥/次（视频等），0=按token计费")

    # 渠道成本价
    cost_input: Mapped[float] = mapped_column(Float, default=0.0, comment="渠道输入成本价 ¥/1M tokens")
    cost_output: Mapped[float] = mapped_column(Float, default=0.0, comment="渠道输出成本价 ¥/1M tokens")
    cost_cache_creation: Mapped[float] = mapped_column(Float, default=0.0, comment="渠道缓存创建成本价 ¥/1M tokens")
    cost_cache_read: Mapped[float] = mapped_column(Float, default=0.0, comment="渠道缓存命中成本价 ¥/1M tokens")
    cost_per_request: Mapped[float] = mapped_column(Float, default=0.0, comment="渠道按次成本价 ¥/次")
    cost_per_second: Mapped[float] = mapped_column(Float, default=0.0, comment="渠道按秒成本价 ¥/秒")

    # 原厂公开参考价，仅用于展示/对照，不限制平台售价。
    price_cap_input: Mapped[float] = mapped_column(Float, default=0.0, comment="输入原厂公开参考价 ¥/1M tokens")
    price_cap_output: Mapped[float] = mapped_column(Float, default=0.0, comment="输出原厂公开参考价 ¥/1M tokens")
    price_cap_request: Mapped[float] = mapped_column(Float, default=0.0, comment="按次原厂公开参考价 ¥/次")
    cap_input: Mapped[float] = mapped_column(Float, default=0.0, comment="官方输入参考价 ¥/1M tokens")
    cap_output: Mapped[float] = mapped_column(Float, default=0.0, comment="官方输出参考价 ¥/1M tokens")
    cap_cache_creation: Mapped[float] = mapped_column(Float, default=0.0, comment="官方缓存创建参考价 ¥/1M tokens")
    cap_cache_read: Mapped[float] = mapped_column(Float, default=0.0, comment="官方缓存命中参考价 ¥/1M tokens")
    cap_per_request: Mapped[float] = mapped_column(Float, default=0.0, comment="官方按次参考价 ¥/次")
    cap_per_second: Mapped[float] = mapped_column(Float, default=0.0, comment="官方按秒参考价 ¥/秒")

    # 用户最终售价
    sale_input: Mapped[float] = mapped_column(Float, default=0.0, comment="用户输入售价 ¥/1M tokens")
    sale_output: Mapped[float] = mapped_column(Float, default=0.0, comment="用户输出售价 ¥/1M tokens")
    sale_cache_creation: Mapped[float] = mapped_column(Float, default=0.0, comment="用户缓存创建售价 ¥/1M tokens")
    sale_cache_read: Mapped[float] = mapped_column(Float, default=0.0, comment="用户缓存命中售价 ¥/1M tokens")
    sale_per_request: Mapped[float] = mapped_column(Float, default=0.0, comment="用户按次售价 ¥/次")
    sale_per_second: Mapped[float] = mapped_column(Float, default=0.0, comment="用户按秒售价 ¥/秒")

    # 限时售价：活动窗口内覆盖 sale_*，结束后自动回落到正常售价
    limited_sale_enabled: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否启用限时售价")
    limited_sale_starts_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="限时售价开始时间")
    limited_sale_ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="限时售价结束时间")
    limited_sale_input: Mapped[float] = mapped_column(Float, default=0.0, comment="限时输入售价 ¥/1M tokens")
    limited_sale_output: Mapped[float] = mapped_column(Float, default=0.0, comment="限时输出售价 ¥/1M tokens")
    limited_sale_cache_creation: Mapped[float] = mapped_column(Float, default=0.0, comment="限时缓存创建售价 ¥/1M tokens")
    limited_sale_cache_read: Mapped[float] = mapped_column(Float, default=0.0, comment="限时缓存命中售价 ¥/1M tokens")
    limited_sale_per_request: Mapped[float] = mapped_column(Float, default=0.0, comment="限时按次售价 ¥/次")
    limited_sale_per_second: Mapped[float] = mapped_column(Float, default=0.0, comment="限时按秒售价 ¥/秒")

    # 模型级计价配置
    markup_ratio: Mapped[float] = mapped_column(Float, default=1.3, comment="模型级倍率")
    pricing_mode: Mapped[str] = mapped_column(String(20), default="token", comment="token/request/second/tiered_second")
    pricing_rules: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="复杂计价规则 JSON")
    price_source_cost: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="渠道成本价来源 synced/manual")
    price_source_cap: Mapped[str | None] = mapped_column(String(20), nullable=True, comment="官方参考价来源 synced/manual")
    price_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="价格更新时间")
    distribution_commission_cap_rate: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
        comment="模型渠道分成上限比例 0-1，按收入比例控制不超过模型毛利率",
    )

    # 模型能力信息
    context_length: Mapped[int] = mapped_column(Integer, default=8000, comment="上下文长度")

    # 对外能力契约：由发布模型拥有，不随当前首选渠道变化。渠道绑定只负责
    # 声明自己能否实现该契约以及如何转为上游请求。
    contract_profile: Mapped[str | None] = mapped_column(
        String(60), nullable=True, comment="对外调用档案，如 vidu_text2video"
    )
    contract_version: Mapped[str] = mapped_column(String(40), default="v1", comment="对外契约版本")
    contract_fixed_parameters: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="对外模型固定规格快照"
    )
    contract_allowed_parameters: Mapped[dict | None] = mapped_column(
        JSON, nullable=True, comment="对外模型可调参数约束快照"
    )

    # 自定义标签
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True, comment="自定义标签列表，如 ['主力','备用']")
    is_hot: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否在模型市场标记为火热")

    # 用户组差异定价倍率: {"free": 1.5, "basic": 1.2, "pro": 1.0, "enterprise": 0.8}
    group_ratios: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="用户组定价倍率")

    # 发布控制
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否对外发布")

    # 可用性检测
    test_status: Mapped[str] = mapped_column(String(20), default="untested",
                                             comment="检测状态: ok/failed/untested")
    test_error: Mapped[str | None] = mapped_column(String(500), nullable=True, comment="最后检测失败原因")
    test_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="最后检测延迟(ms)")
    tested_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, comment="最后检测时间")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), onupdate=lambda: _now_shanghai())

    # 关联的渠道提供者
    providers = relationship("ModelProvider", back_populates="published_model", cascade="all, delete-orphan")

    def limited_sale_status(self, now: datetime | None = None) -> str:
        """返回限时售价状态: disabled/scheduled/active/expired/invalid。"""
        if not self.limited_sale_enabled:
            return "disabled"
        if not self.limited_sale_ends_at:
            return "invalid"

        current = _as_shanghai_naive(now)
        starts_at = _as_shanghai_naive(self.limited_sale_starts_at) if self.limited_sale_starts_at else None
        ends_at = _as_shanghai_naive(self.limited_sale_ends_at)
        if starts_at and current < starts_at:
            return "scheduled"
        if current >= ends_at:
            return "expired"
        return "active"

    def is_limited_sale_active(self, now: datetime | None = None) -> bool:
        return self.limited_sale_status(now) == "active"

    def _effective_sale_value(self, limited_field: str, sale_field: str, fallback_field: str | None = None) -> float:
        if self.is_limited_sale_active():
            limited_value = getattr(self, limited_field, 0.0) or 0.0
            # 0 is a valid promotional price: it means the model is free during the active window.
            return float(limited_value)
        value = getattr(self, sale_field, 0.0) or 0.0
        if value > 0 or not fallback_field:
            return float(value)
        return float(getattr(self, fallback_field, 0.0) or 0.0)

    @property
    def effective_sale_input(self) -> float:
        return self._effective_sale_value("limited_sale_input", "sale_input", "input_price")

    @property
    def effective_sale_output(self) -> float:
        return self._effective_sale_value("limited_sale_output", "sale_output", "output_price")

    @property
    def effective_sale_cache_creation(self) -> float:
        return self._effective_sale_value("limited_sale_cache_creation", "sale_cache_creation")

    @property
    def effective_sale_cache_read(self) -> float:
        return self._effective_sale_value("limited_sale_cache_read", "sale_cache_read")

    @property
    def effective_sale_per_request(self) -> float:
        return self._effective_sale_value("limited_sale_per_request", "sale_per_request", "price_per_request")

    @property
    def effective_sale_per_second(self) -> float:
        return self._effective_sale_value("limited_sale_per_second", "sale_per_second")


class ModelProvider(Base):
    """模型-渠道映射 — 定义一个发布模型由哪些渠道提供服务"""
    __tablename__ = "model_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    published_model_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("published_models.id", ondelete="CASCADE"), nullable=False, index=True)
    channel_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("channels.id", ondelete="CASCADE"), nullable=False, index=True)
    upstream_model: Mapped[str] = mapped_column(String(100), nullable=False,
                                                comment="上游实际模型名，发给渠道的名称")
    # 指向精确的渠道模型/SKU。旧数据为空时仍按 channel_id + upstream_model 回退，
    # 以兼容历史绑定；新绑定必须优先写入此字段，避免同一上游模型的多个规格混淆。
    channel_model_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("channel_models.id", ondelete="SET NULL"), nullable=True, index=True,
        comment="精确绑定的渠道模型/SKU",
    )

    # 路由优先级: 数值越小越优先
    priority: Mapped[int] = mapped_column(Integer, default=0, comment="路由优先级，越小越优先")
    # 同一路由层内的分流权重。为空时回退到 Channel.weight，保持旧数据行为。
    weight: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="发布模型内同层分流权重；NULL 表示继承渠道权重"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    endpoint_type: Mapped[str | None] = mapped_column(String(40), nullable=True, comment="调用端点类型")
    protocol_profile: Mapped[str | None] = mapped_column(String(60), nullable=True, comment="协议配置档案")
    test_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True, comment="模型探活请求模板")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())

    # 关联
    published_model = relationship("PublishedModel", back_populates="providers")
    channel = relationship("Channel")
    channel_model = relationship("ChannelModel", foreign_keys=[channel_model_id])

    # ── 兼容属性：让现有代码（billing、provider adapter）无需修改 ──

    def _bound_channel_model(self):
        """返回本次路由绑定的渠道模型。

        不能在属性中触发异步 ORM 的懒加载；路由查询会预加载
        ``channel.models``。在未预加载的旧调用处，安全回退到发布模型
        的历史参考成本，避免请求期间产生 MissingGreenlet。
        """
        direct = self.__dict__.get("channel_model")
        if direct is not None:
            return direct
        channel = self.__dict__.get("channel")
        models = channel.__dict__.get("models") if channel is not None else None
        if not models:
            return None
        if self.channel_model_id:
            exact = next((model for model in models if model.id == self.channel_model_id), None)
            if exact is not None:
                return exact
        return next(
            (
                model for model in models
                if model.upstream_model == self.upstream_model
                or model.model_name == self.upstream_model
            ),
            None,
        )

    @property
    def model_name(self) -> str:
        """兼容 ChannelModel.model_name"""
        return self.published_model.model_id

    @property
    def input_price(self) -> float:
        """兼容 ChannelModel.input_price — 默认返回用户输入售价"""
        return self.published_model.effective_sale_input

    @property
    def output_price(self) -> float:
        """兼容 ChannelModel.output_price"""
        return self.published_model.effective_sale_output

    @property
    def price_per_request(self) -> float:
        """兼容 ChannelModel.price_per_request — 默认返回用户按次售价"""
        return self.published_model.effective_sale_per_request

    @property
    def price_cap_input(self) -> float:
        return self.published_model.cap_input or self.published_model.price_cap_input

    @property
    def price_cap_output(self) -> float:
        return self.published_model.cap_output or self.published_model.price_cap_output

    @property
    def price_cap_request(self) -> float:
        return self.published_model.cap_per_request or self.published_model.price_cap_request

    @property
    def cost_input(self) -> float:
        channel_model = self._bound_channel_model()
        if channel_model is not None:
            return channel_model.input_price or 0.0
        return self.published_model.cost_input or 0.0

    @property
    def cost_output(self) -> float:
        channel_model = self._bound_channel_model()
        if channel_model is not None:
            return channel_model.output_price or 0.0
        return self.published_model.cost_output or 0.0

    @property
    def cost_cache_creation(self) -> float:
        channel_model = self._bound_channel_model()
        if channel_model is not None:
            return channel_model.cache_creation_price or 0.0
        return self.published_model.cost_cache_creation or 0.0

    @property
    def cost_cache_read(self) -> float:
        channel_model = self._bound_channel_model()
        if channel_model is not None:
            return channel_model.cache_read_price or 0.0
        return self.published_model.cost_cache_read or 0.0

    @property
    def cost_per_request(self) -> float:
        channel_model = self._bound_channel_model()
        if channel_model is not None:
            value = channel_model.price_per_request or 0.0
            if value > 0:
                return value
        return self.published_model.cost_per_request or self.published_model.price_per_request or 0.0

    @property
    def cost_per_second(self) -> float:
        channel_model = self._bound_channel_model()
        if channel_model is not None:
            value = channel_model.price_per_second or 0.0
            if value > 0:
                return value
        return self.published_model.cost_per_second or 0.0

    @property
    def fixed_parameters(self) -> dict | None:
        channel_model = self._bound_channel_model()
        return channel_model.fixed_parameters if channel_model is not None else None

    @property
    def allowed_parameters(self) -> dict | None:
        channel_model = self._bound_channel_model()
        return channel_model.allowed_parameters if channel_model is not None else None

    @property
    def cap_input(self) -> float:
        return self.published_model.cap_input or self.published_model.price_cap_input or 0.0

    @property
    def cap_output(self) -> float:
        return self.published_model.cap_output or self.published_model.price_cap_output or 0.0

    @property
    def cap_cache_creation(self) -> float:
        return self.published_model.cap_cache_creation or 0.0

    @property
    def cap_cache_read(self) -> float:
        return self.published_model.cap_cache_read or 0.0

    @property
    def cap_per_request(self) -> float:
        return self.published_model.cap_per_request or self.published_model.price_cap_request or 0.0

    @property
    def cap_per_second(self) -> float:
        return self.published_model.cap_per_second or 0.0

    @property
    def sale_input(self) -> float:
        return self.published_model.effective_sale_input

    @property
    def sale_output(self) -> float:
        return self.published_model.effective_sale_output

    @property
    def sale_cache_creation(self) -> float:
        return self.published_model.effective_sale_cache_creation

    @property
    def sale_cache_read(self) -> float:
        return self.published_model.effective_sale_cache_read

    @property
    def sale_per_request(self) -> float:
        return self.published_model.effective_sale_per_request

    @property
    def sale_per_second(self) -> float:
        return self.published_model.effective_sale_per_second

    @property
    def markup_ratio(self) -> float:
        return self.published_model.markup_ratio or 1.0

    @property
    def pricing_mode(self) -> str:
        return self.published_model.pricing_mode or "token"

    @property
    def pricing_rules(self) -> dict | None:
        return self.published_model.pricing_rules

    @property
    def distribution_commission_cap_rate(self) -> float:
        return self.published_model.distribution_commission_cap_rate or 0.0

    @property
    def endpoint_type_resolved(self) -> str:
        from app.core.model_protocols import normalize_endpoint_type
        channel_model = self._bound_channel_model()
        if channel_model is not None and channel_model.endpoint_type:
            return normalize_endpoint_type(channel_model.endpoint_type, channel_model.upstream_model, self.published_model.category)
        return normalize_endpoint_type(self.endpoint_type, self.upstream_model, self.published_model.category)

    @property
    def protocol_profile_resolved(self) -> str:
        from app.core.model_protocols import infer_protocol_profile
        channel_model = self._bound_channel_model()
        if channel_model is not None and channel_model.protocol_profile:
            return channel_model.protocol_profile
        return self.protocol_profile or infer_protocol_profile(
            self.upstream_model,
            self.published_model.category,
            self.endpoint_type_resolved,
        )

    @property
    def fallback_priority(self) -> int:
        """兼容 ChannelModel.fallback_priority"""
        return self.priority
