import logging
import random
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.cache import channel_cache
from app.core.channel_balance import evaluate_channel_balance_guard, refresh_channel_balance
from app.core.public_model_contract import (
    contract_profile_for_model,
    provider_matches_public_contract,
    public_parameter_contract,
)
from app.core.model_protocols import infer_endpoint_type, infer_protocol_profile
from app.core.model_provider_utils import loaded_channel, provider_has_usable_channel
from app.core.json_safety import finite_float, json_safe_value
from app.core.user_errors import (
    is_quota_exhausted_error,
    is_request_payload_error,
    is_upstream_rate_limit_error,
    quota_reset_backoff_seconds,
)
from app.models.channel import Channel, ChannelModel
from app.models.published_model import PublishedModel, ModelProvider
from app.config import now_shanghai

logger = logging.getLogger(__name__)

# Redis 并发计数 key 前缀
_CONCURRENCY_PREFIX = "concurrency:"
# 并发计数 TTL（秒）— 兜底过期防止泄漏
_CONCURRENCY_TTL = 120

_DEFAULT_IMAGE_SIZES = ["256x256", "512x512", "1024x1024", "1024x1536", "1536x1024"]
_GPT_IMAGE_1_SIZES = ["1024x1024", "1024x1536", "1536x1024"]
_GEMINI_IMAGE_SIZES = ["1024x1024", "1024x1536", "1536x1024", "1024x1792", "1792x1024"]
_WAN_IMAGE_SIZES = ["1280*1280", "1104*1472", "1472*1104", "960*1696", "1696*960"]


def _dedupe_strings(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _is_image_size_value(value: object) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    parts = re.split(r"[xX*×]", text)
    return len(parts) == 2 and all(part.strip().isdigit() for part in parts)


def _image_sizes_from_pricing_rules(rules: dict | None) -> list[str]:
    if not isinstance(rules, dict):
        return []

    candidates = (
        rules.get("image_sizes")
        or rules.get("supported_sizes")
        or rules.get("sizes")
        or rules.get("size_options")
    )

    parameters = rules.get("parameters")
    if candidates is None and isinstance(parameters, dict):
        size = parameters.get("size")
        if isinstance(size, dict):
            candidates = size.get("enum") or size.get("options") or size.get("values")
        elif isinstance(size, list):
            candidates = size

    if isinstance(candidates, str):
        candidates = [part.strip() for part in candidates.split(",")]
    if not isinstance(candidates, list):
        return []

    return _dedupe_strings([str(value).strip() for value in candidates if _is_image_size_value(value)])


def _image_sizes_for_model(model_id: str, category: str | None, pricing_rules: dict | None = None) -> list[str]:
    if (category or "").lower() != "image":
        return []

    configured = _image_sizes_from_pricing_rules(pricing_rules)
    if configured:
        return configured

    name = (model_id or "").lower()
    if "wan" in name and any(key in name for key in ("t2i", "i2i", "image")):
        return _WAN_IMAGE_SIZES
    if "gpt-image-1" in name:
        return _GPT_IMAGE_1_SIZES
    if "gemini" in name and "image" in name:
        return _GEMINI_IMAGE_SIZES
    return _DEFAULT_IMAGE_SIZES


def _cache_route_rows(kind: str, rows: list[ModelProvider | ChannelModel]) -> dict:
    return {"kind": kind, "ids": [row.id for row in rows]}


def _sort_by_cached_ids(rows: list[ModelProvider | ChannelModel], ids: list[str]) -> list[ModelProvider | ChannelModel]:
    order = {row_id: index for index, row_id in enumerate(ids)}
    return sorted(rows, key=lambda row: order.get(row.id, len(order)))


async def _load_cached_route_rows(
    db: AsyncSession,
    cache_entry: object,
) -> list[ModelProvider | ChannelModel] | None:
    if not isinstance(cache_entry, dict):
        return None
    kind = cache_entry.get("kind")
    ids = [str(row_id) for row_id in cache_entry.get("ids", []) if row_id]
    if not ids:
        return []

    if kind == "model_provider":
        query = (
            select(ModelProvider)
            .join(PublishedModel)
            .join(Channel, ModelProvider.channel_id == Channel.id)
            .where(
                ModelProvider.id.in_(ids),
                PublishedModel.is_published == True,
                ModelProvider.is_active == True,
                Channel.is_active == True,
            )
            .options(
                selectinload(ModelProvider.channel).selectinload(Channel.models),
                selectinload(ModelProvider.published_model),
            )
        )
    elif kind == "channel_model":
        query = (
            select(ChannelModel)
            .join(Channel, ChannelModel.channel_id == Channel.id)
            .where(
                ChannelModel.id.in_(ids),
                ChannelModel.is_active == True,
                Channel.is_active == True,
            )
            .options(selectinload(ChannelModel.channel))
        )
    else:
        return None

    result = await db.execute(query)
    return _sort_by_cached_ids(result.scalars().all(), ids)


async def _redis_incr_concurrency(channel_id: str) -> int:
    """Redis 原子递增并发计数，返回当前值"""
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        key = f"{_CONCURRENCY_PREFIX}{channel_id}"
        val = await redis.incr(key)
        await redis.expire(key, _CONCURRENCY_TTL)
        return val
    except (ConnectionError, OSError, TimeoutError) as e:
        logger.warning(f"Redis concurrency incr failed for channel {channel_id}: {e}")
        return 0  # Redis 不可用时不限制
    except Exception as e:
        logger.error(f"Unexpected error in concurrency incr for channel {channel_id}: {e}")
        return 0


async def _redis_decr_concurrency(channel_id: str):
    """Redis 原子递减并发计数"""
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        key = f"{_CONCURRENCY_PREFIX}{channel_id}"
        val = await redis.decr(key)
        if val < 0:
            await redis.set(key, 0, ex=_CONCURRENCY_TTL)
    except (ConnectionError, OSError, TimeoutError) as e:
        logger.warning(f"Redis concurrency decr failed for channel {channel_id}: {e}")
    except Exception as e:
        logger.error(f"Unexpected error in concurrency decr for channel {channel_id}: {e}")


async def _redis_get_concurrency(channel_id: str) -> int:
    """读取渠道当前在途请求数；Redis 异常时返回 0（退化为按权重随机）。"""
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        val = await redis.get(f"{_CONCURRENCY_PREFIX}{channel_id}")
        return max(0, int(val or 0))
    except Exception:
        return 0


async def release_concurrency(channel_id: str):
    """安全释放并发计数，供外部调用（如请求中断、超时等异常场景）"""
    await _redis_decr_concurrency(channel_id)


def _effective_route_weight(mp, ch) -> int:
    """同层分流权重：绑定级优先，未配置时回退渠道权重，缺省 1。"""
    try:
        value = getattr(mp, "weight", None)
        if value is None or int(value or 0) <= 0:
            value = getattr(ch, "weight", 1)
        return max(1, int(value or 1))
    except (TypeError, ValueError):
        return 1


def _route_load(candidate) -> float:
    """加权最少连接：在途数除以权重，权重越高可承载的在途越多。"""
    inflight, ch, mp = candidate
    return inflight / _effective_route_weight(mp, ch)


def _order_same_tier_candidates(candidates: list) -> list:
    """同层排序：先按加权在途负载取最小的一组，再按权重随机。"""
    min_load = min(_route_load(cand) for cand in candidates)
    least = [cand for cand in candidates if _route_load(cand) - min_load <= 1e-12]
    return _weighted_order(least) + sorted(
        (cand for cand in candidates if _route_load(cand) - min_load > 1e-12),
        key=_route_load,
    )


def _weighted_order(candidates: list) -> list:
    """按有效分流权重加权随机排序（不放回抽样），权重缺省为 1。"""
    remaining = list(candidates)
    ordered = []
    while remaining:
        weights = [_effective_route_weight(mp, ch) for _inflight, ch, mp in remaining]
        pick = random.uniform(0, sum(weights))
        acc = 0.0
        for i, w in enumerate(weights):
            acc += w
            if pick <= acc:
                ordered.append(remaining.pop(i))
                break
        else:
            ordered.append(remaining.pop())
    return ordered


# 上游限流后的软退避秒数。默认 60s：限流窗口通常按分钟计，冷却期内路由
# 直接走下一优先级渠道，避免每个新请求都先撞一次 429（高峰期一次 429 可能
# 要等十几秒才返回，是 TTFT 恶化的主要来源）。可按渠道用
# extra_config.rate_limit_backoff_seconds 覆盖。
RL_BACKOFF_DEFAULT_SECONDS = 60
# 套餐额度窗口耗尽（周/月/5小时上限）的默认退避：30 分钟；能解析出上游
# 重置时间时以解析结果为准（上限 24 小时）。
RL_QUOTA_BACKOFF_DEFAULT_SECONDS = 1800


async def _redis_set_rl_backoff(channel_id: str, seconds: int) -> None:
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        await redis.set(f"{_CONCURRENCY_PREFIX}rl-backoff:{channel_id}", "1", ex=seconds)
    except Exception as e:
        logger.debug(f"Failed to set rate-limit backoff for channel {channel_id}: {e}")


async def _redis_rl_backoff_ttl(channel_id: str) -> int:
    """渠道限流冷却剩余秒数；Redis 异常时返回 0（不退避，宁撞勿拒）。"""
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        return max(0, int(await redis.ttl(f"{_CONCURRENCY_PREFIX}rl-backoff:{channel_id}") or 0))
    except Exception:
        return 0


@asynccontextmanager
async def channel_concurrency_guard(channel_id: str):
    """并发计数上下文管理器，确保任何退出路径都释放计数

    用法:
        async with channel_concurrency_guard(channel.id):
            # 执行上游请求
            result = await provider.chat_completions(body)
    """
    try:
        yield
    finally:
        await _redis_decr_concurrency(channel_id)


class ChannelRouter:
    """渠道路由器 - 负责按预配置顺序选择渠道并处理故障切换"""

    @staticmethod
    async def select_channel(
        db: AsyncSession,
        model_name: str,
        exclude_channel_ids: list[str] | None = None,
    ) -> tuple[Channel, ModelProvider | ChannelModel] | None:
        """为指定模型选择最佳渠道

        查询路径: PublishedModel → ModelProvider → Channel

        路由策略（严格顺序）:
        1. 按 ModelProvider.priority 升序（越小越优先）
        2. 同 priority 按 Channel.priority 降序
        3. 排除已失败的渠道
        4. 跳过不健康的渠道
        5. 跳过已达并发上限的渠道
        """
        exclude = set(exclude_channel_ids or [])

        # 尝试从内存缓存获取路由行 ID。不要缓存 ORM 实例本身；请求结束后
        # 实例会脱离 session，再访问 relationship 会触发 DetachedInstanceError。
        cache_key = f"channels:{model_name}"
        cache_entry = channel_cache.get(cache_key)
        providers = await _load_cached_route_rows(db, cache_entry)

        if providers is None:
            # 缓存未命中，查询 DB: PublishedModel → ModelProvider → Channel
            query = (
                select(ModelProvider)
                .join(PublishedModel)
                .join(Channel, ModelProvider.channel_id == Channel.id)
                .where(
                    PublishedModel.model_id == model_name,
                    PublishedModel.is_published == True,
                    ModelProvider.is_active == True,
                    Channel.is_active == True,
                )
                .options(
                    selectinload(ModelProvider.channel).selectinload(Channel.models),
                    selectinload(ModelProvider.published_model),
                )
                .order_by(ModelProvider.priority.asc(), Channel.priority.desc())
            )
            result = await db.execute(query)
            providers = result.scalars().all()
            if providers:
                channel_cache.set(cache_key, _cache_route_rows("model_provider", providers))

        if not providers:
            query = (
                select(ChannelModel)
                .join(Channel, ChannelModel.channel_id == Channel.id)
                .where(
                    ChannelModel.model_name == model_name,
                    ChannelModel.is_active == True,
                    Channel.is_active == True,
                )
                .options(selectinload(ChannelModel.channel))
                .order_by(ChannelModel.fallback_priority.asc(), Channel.priority.desc())
            )
            result = await db.execute(query)
            providers = result.scalars().all()
            if providers:
                channel_cache.set(cache_key, _cache_route_rows("channel_model", providers))
            else:
                return None

        # 发布模型拥有对外契约。渠道绑定若不能实现同一档案和同一规格，绝不
        # 参与回退，避免“模型名相同但分辨率/接口语义不同”时静默切错渠道。
        providers = [
            mp for mp in providers
            if not isinstance(mp, ModelProvider) or provider_matches_public_contract(mp.published_model, mp)
        ]

        # 按优先级分层选路：同层（相同 ModelProvider.priority，即同一上游的
        # 多个 key/渠道）内做最少在途（least-busy）负载均衡——在途相同按
        # channel.weight 加权随机，权重可反映上游额度差异；跨层严格降级，
        # 整层不可用才尝试下一层。
        # 限流退避的渠道记入 deferred：所有层都不可用时它们兜底，
        # 退避本身绝不能成为"无可用渠道"的原因。
        deferred: list = []
        idx = 0
        total = len(providers)
        while idx < total:
            tier_priority = getattr(providers[idx], "priority", None)
            tier: list[tuple[int, Channel, ModelProvider]] = []
            while idx < total and getattr(providers[idx], "priority", None) == tier_priority:
                mp = providers[idx]
                idx += 1
                ch = loaded_channel(mp)
                if ch is None:
                    continue
                if ch.id in exclude or ch.status == "down":
                    continue

                refresh_channel_balance(ch)
                allowed, reason = evaluate_channel_balance_guard(ch)
                if not allowed:
                    logger.info(f"Channel {ch.name} skipped by balance guard: {reason}")
                    continue

                if await _redis_rl_backoff_ttl(ch.id) > 0:
                    deferred.append(mp)
                    continue

                tier.append((await _redis_get_concurrency(ch.id), ch, mp))

            if not tier:
                continue

            cap_ok = [
                (inflight, ch, mp)
                for inflight, ch, mp in tier
                if ch.max_concurrency <= 0 or inflight < ch.max_concurrency
            ]
            if not cap_ok:
                for _inflight, ch, _mp in tier:
                    logger.debug(f"Channel {ch.name} skipped: at max concurrency ({ch.max_concurrency})")
                continue

            min_load = min(_route_load(cand) for cand in cap_ok)
            ordered = _order_same_tier_candidates(cap_ok)
            for _inflight, ch, mp in ordered:
                current = await _redis_incr_concurrency(ch.id)
                if ch.max_concurrency > 0 and current > ch.max_concurrency:
                    await _redis_decr_concurrency(ch.id)
                    continue
                if len(cap_ok) > 1:
                    logger.info(
                        f"Channel {ch.name} selected among {len(cap_ok)} same-priority "
                        f"channels (weighted least load={min_load:.3f})"
                    )
                return ch, mp

        for mp in deferred:
            ch = loaded_channel(mp)
            if ch is None or ch.id in exclude:
                continue
            logger.info(f"Channel {ch.name} serving despite rate-limit backoff (no alternative)")
            if ch.max_concurrency > 0:
                current = await _redis_incr_concurrency(ch.id)
                if current > ch.max_concurrency:
                    await _redis_decr_concurrency(ch.id)
                    continue
                return ch, mp
            else:
                await _redis_incr_concurrency(ch.id)
                return ch, mp

        return None

    @staticmethod
    async def select_all_channels(
        db: AsyncSession,
        model_name: str,
    ) -> list[tuple[Channel, ModelProvider]]:
        """获取某模型的所有可用渠道（按顺序），用于预配置展示"""
        query = (
            select(ModelProvider)
            .join(PublishedModel)
            .join(Channel, ModelProvider.channel_id == Channel.id)
            .where(
                PublishedModel.model_id == model_name,
                PublishedModel.is_published == True,
                ModelProvider.is_active == True,
                Channel.is_active == True,
            )
            .options(
                selectinload(ModelProvider.channel).selectinload(Channel.models),
                selectinload(ModelProvider.published_model),
            )
            .order_by(ModelProvider.priority.asc(), Channel.priority.desc())
        )
        result = await db.execute(query)
        providers = [
            mp for mp in result.scalars().all()
            if loaded_channel(mp) is not None and provider_matches_public_contract(mp.published_model, mp)
        ]
        return [(loaded_channel(mp), mp) for mp in providers if loaded_channel(mp) is not None]

    @staticmethod
    async def report_success(db: AsyncSession, channel: Channel):
        """报告渠道调用成功"""
        await _redis_decr_concurrency(channel.id)

        # 渠道实体始终带有该字段；这里用 getattr 保持轻量级调用桩与健康检查
        # 适配器可复用，且不改变真实渠道的恢复行为。
        if getattr(channel, "consecutive_failures", 0) > 0:
            channel.consecutive_failures = 0
            if getattr(channel, "status", None) == "degraded":
                channel.status = "active"
            await db.flush()

    @staticmethod
    async def report_failure(
        db: AsyncSession,
        channel: Channel,
        error: str | None = None,
        *,
        count_towards_channel: bool = True,
    ):
        """报告调用失败；请求级空响应不应触发渠道熔断。

        上游限流（429）说明账号并发/频率打满，渠道本身是健康的：
        把限流计入熔断会让整个渠道在业务高峰反复 down/active 横跳
        （glm-5.3 这类单渠道模型随之整体不可用），因此限流同样不计入。
        """
        await _redis_decr_concurrency(channel.id)
        if not count_towards_channel:
            return
        if is_upstream_rate_limit_error(error):
            # 软退避：冷却期内路由优先走其他渠道；这是"用切换代替熔断"，
            # 渠道健康状态保持不变，冷却结束自动回归原优先级。
            extra = getattr(channel, "extra_config", None)
            if is_quota_exhausted_error(error):
                # 套餐额度窗口耗尽（周/5小时上限）：退避到上游给出的重置
                # 时间（解析失败回退 30 分钟），避免每分钟盲试死渠道。
                parsed = quota_reset_backoff_seconds(error)
                try:
                    fallback = int((extra or {}).get("quota_backoff_seconds") or RL_QUOTA_BACKOFF_DEFAULT_SECONDS)
                except (TypeError, ValueError):
                    fallback = RL_QUOTA_BACKOFF_DEFAULT_SECONDS
                backoff = parsed or max(1, fallback)
                logger.info(f"Channel {channel.name} quota window exhausted, backoff {backoff}s until reset")
            else:
                try:
                    backoff = int((extra or {}).get("rate_limit_backoff_seconds") or RL_BACKOFF_DEFAULT_SECONDS)
                except (TypeError, ValueError):
                    backoff = RL_BACKOFF_DEFAULT_SECONDS
            backoff = max(1, backoff)
            await _redis_set_rl_backoff(channel.id, backoff)
            logger.info(
                f"Channel {channel.name} ({channel.id}) upstream rate limited, "
                f"soft backoff {backoff}s (not counted toward breaker): {error}"
            )
            return

        if is_request_payload_error(error):
            # 请求载荷问题（如对话历史 tool_calls 链断裂）：同一报文在任何
            # 渠道都会被拒，渠道是健康的。计入熔断会让一个用户的坏会话把
            # 整个渠道打下线。原样把真实错误返回给调用方，由其修复会话。
            logger.info(
                f"Channel {channel.name} ({channel.id}) rejected request payload "
                f"(not counted toward breaker): {error}"
            )
            return

        channel.consecutive_failures += 1
        if channel.consecutive_failures >= channel.max_failures:
            prev_status = channel.status
            channel.status = "down"
            logger.warning(f"Channel {channel.name} ({channel.id}) marked as DOWN after {channel.consecutive_failures} failures")
            # 渠道标记为 down 时清除相关模型的缓存，让后续请求看到最新状态
            # 只清除该渠道涉及的模型缓存，而非全量清除
            try:
                for cm in channel.models:
                    channel_cache.delete(f"channels:{cm.model_name}")
            except Exception as e:
                logger.warning(f"Failed to clear model caches for channel {channel.name}, falling back to full clear: {e}")
                channel_cache.clear()
            if prev_status != "down":
                import asyncio
                from app.core.alerts import send_channel_down_alert
                asyncio.create_task(send_channel_down_alert(channel.name))
        elif channel.consecutive_failures >= 1:
            channel.status = "degraded"
        channel.last_health_check = now_shanghai()
        await db.flush()

    @staticmethod
    async def check_model_availability(db: AsyncSession, model_name: str) -> dict:
        """检查某模型的所有渠道可用性，返回状态摘要"""
        query = (
            select(ModelProvider)
            .join(PublishedModel)
            .join(Channel, ModelProvider.channel_id == Channel.id)
            .where(
                PublishedModel.model_id == model_name,
                ModelProvider.is_active == True,
                Channel.is_active == True,
            )
            .options(
                selectinload(ModelProvider.channel).selectinload(Channel.models),
                selectinload(ModelProvider.published_model),
            )
            .order_by(ModelProvider.priority.asc())
        )
        result = await db.execute(query)
        providers = [
            mp for mp in result.scalars().all()
            if loaded_channel(mp) is not None and provider_matches_public_contract(mp.published_model, mp)
        ]

        channel_rows = [(mp, loaded_channel(mp)) for mp in providers]
        total = len(channel_rows)
        active = sum(1 for _mp, ch in channel_rows if ch.status == "active")
        degraded = sum(1 for _mp, ch in channel_rows if ch.status == "degraded")
        down = sum(1 for _mp, ch in channel_rows if ch.status == "down")

        if total == 0:
            status = "no_channel"
        elif active > 0:
            status = "available"
        elif degraded > 0:
            status = "degraded"
        else:
            status = "all_down"

        return {
            "model": model_name,
            "status": status,
            "total_channels": total,
            "active": active,
            "degraded": degraded,
            "down": down,
            "channels": [
                {
                    "channel_id": ch.id,
                    "channel_name": ch.name,
                    "provider": ch.provider,
                    "upstream_model": mp.upstream_model,
                    "priority": mp.priority,
                    "channel_status": ch.status,
                    "consecutive_failures": ch.consecutive_failures,
                }
                for mp, ch in channel_rows
            ],
        }

    @staticmethod
    async def get_available_models(db: AsyncSession) -> list[dict]:
        """获取所有已发布且至少有一个可用渠道的模型列表"""
        query = (
            select(PublishedModel)
            .where(PublishedModel.is_published == True)
            .options(
                selectinload(PublishedModel.providers)
                .selectinload(ModelProvider.channel)
                .selectinload(Channel.models)
            )
        )
        result = await db.execute(query)
        published_models = result.scalars().all()

        models_list = []
        for pm in published_models:
            # 只返回有至少一个活跃渠道的模型
            active_providers = sorted(
                [
                    mp for mp in pm.providers
                    if (
                        provider_has_usable_channel(mp)
                        and provider_matches_public_contract(pm, mp)
                    )
                ],
                key=lambda mp: (
                    mp.priority,
                    -(loaded_channel(mp).priority or 0),
                    mp.id,
                ),
            )
            if not active_providers:
                continue

            providers = sorted({loaded_channel(mp).provider for mp in active_providers if loaded_channel(mp)})
            primary_provider = active_providers[0]
            capabilities = {
                "image_sizes": _image_sizes_for_model(pm.model_id, pm.category, pm.pricing_rules),
                "parameter_contract": public_parameter_contract(pm, primary_provider),
            }
            models_list.append({
                "id": pm.model_id,
                "object": "model",
                "created": int(pm.created_at.timestamp()) if pm.created_at else 0,
                "owned_by": providers[0] if providers else "unknown",
                "category": pm.category or "chat",
                "description": pm.description or "",
                "example_prompt": pm.example_prompt or "",
                "example_assets": pm.example_assets or [],
                "pricing": {
                    "mode": pm.pricing_mode or "token",
                    "input": finite_float(pm.effective_sale_input),
                    "output": finite_float(pm.effective_sale_output),
                    "cache_creation": finite_float(pm.effective_sale_cache_creation),
                    "cache_read": finite_float(pm.effective_sale_cache_read),
                    "request": finite_float(pm.effective_sale_per_request),
                    "second": finite_float(pm.effective_sale_per_second),
                    "currency": "CNY",
                    "limited_sale_active": pm.is_limited_sale_active(),
                    "limited_sale_ends_at": pm.limited_sale_ends_at.isoformat() if pm.limited_sale_ends_at else None,
                },
                "providers": providers,
                "channel_count": len(active_providers),
                "endpoint_type": primary_provider.endpoint_type_resolved if primary_provider else infer_endpoint_type(pm.model_id, pm.category),
                "protocol_profile": contract_profile_for_model(pm, primary_provider),
                "capabilities": capabilities,
                "image_sizes": capabilities["image_sizes"],
            })

        return json_safe_value(models_list)
