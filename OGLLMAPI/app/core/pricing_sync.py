"""模型定价同步

支持两种价格来源:
1. 上游 /api/pricing 接口实时同步（new-api 兼容格式，倍率制转 ¥/1M tokens）
2. 本地默认定价表兜底（单位: ¥/1M tokens）
"""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import async_session
from app.models.channel import Channel, ChannelModel
from app.models.published_model import PublishedModel, ModelProvider
from app.core.upstream_headers import bearer_auth_headers
from app.config import now_shanghai

logger = logging.getLogger(__name__)

# new-api 基准价: ¥14.4/1M tokens（倍率 1.0 = $2/1M × 7.2 汇率）
USD_TO_CNY = 7.2
NEW_API_BASE_PRICE_CNY = 2.0 * USD_TO_CNY  # = 14.4

# 本地默认定价表兜底 (¥ per 1M tokens): {model_pattern: (input_price, output_price)}
DEFAULT_PRICING = {
    # OpenAI
    "gpt-4o": (18.0, 72.0), "gpt-4o-mini": (1.08, 4.32),
    "gpt-4-turbo": (72.0, 216.0), "gpt-4.1": (14.4, 57.6),
    "gpt-3.5-turbo": (3.6, 10.8),
    "gpt-5": (72.0, 216.0), "gpt-5-mini": (10.8, 43.2),
    "o1": (108.0, 432.0), "o1-mini": (21.6, 86.4), "o3-mini": (7.92, 31.68),
    # Anthropic
    "claude-opus-4": (108.0, 540.0), "claude-sonnet-4": (21.6, 108.0),
    "claude-3.5-sonnet": (21.6, 108.0), "claude-3.5-haiku": (5.76, 28.8),
    # Google
    "gemini-2.0-flash": (1.08, 4.32),
    "gemini-2.5-pro": (9.0, 72.0), "gemini-2.5-flash": (1.08, 4.32),
    "gemini-3-pro": (18.0, 108.0), "gemini-3-flash": (1.08, 4.32),
    # DeepSeek
    "deepseek-chat": (1.0, 4.0), "deepseek-reasoner": (2.0, 8.0),
    "deepseek-v3": (1.0, 4.0), "deepseek-r1": (2.0, 8.0),
    # 国产
    "qwen-turbo": (2.0, 6.0), "qwen-plus": (4.0, 12.0), "qwen-max": (20.0, 60.0),
    "glm-4": (7.0, 21.0), "glm-3-turbo": (1.0, 2.0),
    "moonshot-v1-32k": (14.0, 14.0), "moonshot-v1-128k": (43.0, 43.0),
    # Grok
    "grok-2": (14.4, 72.0), "grok-3-beta": (21.6, 108.0), "grok-4": (28.8, 201.6),
    # Embeddings
    "text-embedding-3-small": (0.14, 0.0), "text-embedding-3-large": (0.94, 0.0),
}


def get_default_pricing(model_name: str) -> tuple[float, float] | None:
    """获取模型默认定价（本地兜底表）"""
    if model_name in DEFAULT_PRICING:
        return DEFAULT_PRICING[model_name]
    for pattern, pricing in DEFAULT_PRICING.items():
        if model_name.startswith(pattern):
            return pricing
    return None


async def fetch_upstream_pricing(base_url: str, api_key: str, timeout: int = 15) -> dict[str, tuple[float, float]]:
    """从上游 /api/pricing 接口拉取定价，转换为 {model_name: (input_price, output_price)} ¥/1M tokens

    自动识别两种格式:

    格式A (new-api): data 是数组，每项有 model_name, model_ratio, completion_ratio
    格式B (one-api/v2): data 是对象，含 model_group.default.ModelPrice + model_completion_ratio
    """
    url = base_url.rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3]
    url = url.rstrip("/") + "/api/pricing"

    async with httpx.AsyncClient(timeout=float(timeout)) as client:
        resp = await client.get(url, headers=bearer_auth_headers(api_key, content_type=None))
        resp.raise_for_status()
        raw = resp.json()

    data = raw.get("data", raw)
    result = {}

    # ── 格式A: new-api（data 是数组） ──
    if isinstance(data, list):
        for item in data:
            name = item.get("model_name")
            if not name:
                continue
            qt = item.get("quota_type", 0)
            mr = float(item.get("model_ratio", 0) or 0)
            mp = float(item.get("model_price", 0) or 0)  # 直接 USD 价格（DMXAPI 等用此字段）
            cr = float(item.get("completion_ratio", 1) or 1)
            if qt == 1:
                # 固定价格（按次）: 优先用 model_ratio（quota点数），兜底用 model_price（USD）
                if mr > 0:
                    price_per_request = round(mr * NEW_API_BASE_PRICE_CNY / 1_000_000, 6)
                elif mp > 0:
                    price_per_request = round(mp * USD_TO_CNY, 4)
                else:
                    continue
                result[name] = (0.0, 0.0, price_per_request)
            else:
                # Token 计费模型：优先用 model_price (USD)，其次用 model_ratio
                if mp > 0:
                    # model_price 是直接 USD 价格，转换为人民币
                    input_price = round(mp * USD_TO_CNY, 4)
                    output_price = round(mp * cr * USD_TO_CNY, 4)
                elif mr > 0:
                    input_price = round(mr * NEW_API_BASE_PRICE_CNY, 4)
                    output_price = round(mr * cr * NEW_API_BASE_PRICE_CNY, 4)
                else:
                    continue
                result[name] = (input_price, output_price, 0.0)
        return result

    # ── 格式B: one-api v2（data 是对象） ──
    if isinstance(data, dict):
        completion_ratios = data.get("model_completion_ratio", {})

        # 从 model_group 中取 default 分组的 ModelPrice
        model_groups = data.get("model_group", {})
        default_group = model_groups.get("default", {})
        if isinstance(default_group, list):
            default_group = dict(default_group)
        group_ratio = float(default_group.get("GroupRatio", 1))
        model_prices = default_group.get("ModelPrice", {})

        for name, mp in model_prices.items():
            if not isinstance(mp, dict):
                continue
            price_type = mp.get("priceType", 0)
            price = float(mp.get("price", 0))
            if price <= 0:
                continue
            cr = float(completion_ratios.get(name, 1))

            if price_type == 0:
                # 倍率制: input = price * 基准价 * GroupRatio
                input_price = round(price * NEW_API_BASE_PRICE_CNY * group_ratio, 4)
                output_price = round(input_price * cr, 4)
                result[name] = (input_price, output_price, 0.0)
            else:
                # 固定价格（按次）
                price_per_request = round(price * NEW_API_BASE_PRICE_CNY * group_ratio / 1_000_000, 6)
                result[name] = (0.0, 0.0, price_per_request)

        return result

    return result


async def sync_channel_pricing(db: AsyncSession, channel: Channel) -> dict:
    """对单个渠道执行价格同步

    Returns: {"updated": N, "skipped": N, "source": "upstream" | "default", "error": None | str}
    """
    now = now_shanghai()
    updated = 0
    skipped = 0
    source = "default"
    error = None

    # 获取该渠道所有模型
    result = await db.execute(
        select(ChannelModel).where(ChannelModel.channel_id == channel.id)
    )
    models = result.scalars().all()
    if not models:
        return {"updated": 0, "skipped": 0, "source": source, "error": None}

    # 尝试从上游 /api/pricing 拉取
    upstream_pricing = {}
    if channel.pricing_sync_enabled:
        try:
            upstream_pricing = await fetch_upstream_pricing(
                channel.base_url, channel.api_key
            )
            source = "upstream"
            logger.info(f"Channel {channel.name}: fetched {len(upstream_pricing)} prices from upstream")
        except Exception as e:
            error = str(e)[:300]
            logger.warning(f"Channel {channel.name}: upstream pricing fetch failed: {e}, falling back to defaults")

    # 更新模型价格
    for cm in models:
        new_price = None
        actual_source = None

        # 优先用上游实时价格
        if upstream_pricing:
            new_price = upstream_pricing.get(cm.upstream_model) or upstream_pricing.get(cm.model_name)
            if new_price:
                actual_source = "synced"

        # 兜底用本地默认表（仅 token 计费模型）
        if not new_price:
            default = get_default_pricing(cm.model_name) or get_default_pricing(cm.upstream_model)
            if default:
                new_price = (default[0], default[1], 0.0)
                actual_source = "default"

        if not new_price:
            skipped += 1
            continue

        inp, out, per_req = new_price

        # 人工确认成本是渠道真实结算口径，任何自动来源都不能覆盖。
        if cm.price_source == "manual":
            skipped += 1
            continue

        # 如果是上游同步，始终更新；如果是默认表，只更新价格全为 0 的
        is_zero = cm.input_price == 0.0 and cm.output_price == 0.0 and cm.price_per_request == 0.0
        if actual_source == "synced" or is_zero:
            cm.input_price = inp
            cm.output_price = out
            cm.price_per_request = per_req
            cm.price_source = actual_source
            updated += 1
        else:
            skipped += 1

    # 更新渠道的同步状态
    if channel.pricing_sync_enabled:
        channel.last_pricing_synced_at = now
        channel.pricing_sync_status = (
            f"updated:{updated}, skipped:{skipped}, source:{source}"
            + (f", error:{error[:100]}" if error else "")
        )

    return {"updated": updated, "skipped": skipped, "source": source, "error": error}


def _suggest_sale(cost: float, markup_ratio: float) -> float:
    if cost <= 0:
        return 0.0
    sale = max(cost, cost * (markup_ratio or 1.0))
    return round(sale, 6)


async def sync_published_model_pricing(
    db: AsyncSession,
    model_id: str | None = None,
    channel_id: str | None = None,
) -> dict:
    """根据已绑定渠道模型回填发布模型的渠道成本价。

    规则：
    - 仅同步渠道成本价和旧兼容字段 input_price/output_price/price_per_request
    - 官方参考价 cap_* 不自动覆盖
    - 用户售价 sale_* 仅在原值为空时按倍率补默认值
    """
    query = (
        select(PublishedModel)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
            .selectinload(Channel.models)
        )
        .order_by(PublishedModel.model_id)
    )
    if model_id:
        query = query.where(PublishedModel.model_id == model_id)
    if channel_id:
        query = query.join(PublishedModel.providers).where(ModelProvider.channel_id == channel_id)

    result = await db.execute(query)
    models = result.scalars().unique().all()

    updated = 0
    skipped = 0
    details = []

    for pm in models:
        active_providers = [
            mp for mp in sorted(pm.providers, key=lambda x: x.priority)
            if mp.is_active and mp.channel and mp.channel.is_active and mp.channel.status != "down"
        ]
        if not active_providers:
            skipped += 1
            continue

        selected_mp = None
        selected_cm = None
        for mp in active_providers:
            cm = next((m for m in mp.channel.models if m.upstream_model == mp.upstream_model), None)
            if cm:
                selected_mp = mp
                selected_cm = cm
                break
        if not selected_cm or not selected_mp:
            skipped += 1
            continue

        new_cost_input = float(selected_cm.input_price or 0.0)
        new_cost_output = float(selected_cm.output_price or 0.0)
        new_cost_per_request = float(selected_cm.price_per_request or 0.0)
        new_cost_per_second = float(selected_cm.price_per_second or 0.0)
        if selected_cm.pricing_mode in ("second", "tiered_second"):
            new_pricing_mode = selected_cm.pricing_mode
        elif new_cost_per_second > 0:
            new_pricing_mode = "second"
        elif selected_cm.pricing_mode == "request" or new_cost_per_request > 0:
            new_pricing_mode = "request"
        else:
            new_pricing_mode = pm.pricing_mode or "token"

        changed = False
        if pm.cost_input != new_cost_input:
            pm.cost_input = new_cost_input
            changed = True
        if pm.cost_output != new_cost_output:
            pm.cost_output = new_cost_output
            changed = True
        if pm.cost_per_request != new_cost_per_request:
            pm.cost_per_request = new_cost_per_request
            changed = True
        if pm.cost_per_second != new_cost_per_second:
            pm.cost_per_second = new_cost_per_second
            changed = True
        if pm.input_price != new_cost_input:
            pm.input_price = new_cost_input
            changed = True
        if pm.output_price != new_cost_output:
            pm.output_price = new_cost_output
            changed = True
        if pm.price_per_request != new_cost_per_request:
            pm.price_per_request = new_cost_per_request
            changed = True
        if pm.pricing_mode != new_pricing_mode:
            pm.pricing_mode = new_pricing_mode
            changed = True

        # 仅对空售价补默认值，避免覆盖管理员已经确认过的卖价
        if new_pricing_mode in ("second", "tiered_second"):
            if (pm.sale_per_second or 0.0) <= 0 and new_cost_per_second > 0:
                pm.sale_per_second = _suggest_sale(new_cost_per_second, pm.markup_ratio or 1.3)
                changed = True
        elif new_pricing_mode == "request":
            if (pm.sale_per_request or 0.0) <= 0 and new_cost_per_request > 0:
                pm.sale_per_request = _suggest_sale(new_cost_per_request, pm.markup_ratio or 1.3)
                changed = True
        else:
            if (pm.sale_input or 0.0) <= 0 and new_cost_input > 0:
                pm.sale_input = _suggest_sale(new_cost_input, pm.markup_ratio or 1.3)
                changed = True
            if (pm.sale_output or 0.0) <= 0 and new_cost_output > 0:
                pm.sale_output = _suggest_sale(new_cost_output, pm.markup_ratio or 1.3)
                changed = True

        if changed:
            pm.price_source_cost = selected_cm.price_source or "synced"
            pm.price_updated_at = now_shanghai()
            updated += 1
            details.append({
                "model_id": pm.model_id,
                "channel_id": selected_mp.channel_id,
                "channel_name": selected_mp.channel.name if selected_mp.channel else selected_mp.channel_id,
                "upstream_model": selected_mp.upstream_model,
            })
        else:
            skipped += 1

    return {"updated": updated, "skipped": skipped, "details": details}


async def sync_all_channel_pricing() -> dict:
    """同步所有开启了价格同步的渠道"""
    async with async_session() as db:
        result = await db.execute(
            select(Channel).where(
                Channel.pricing_sync_enabled == True,
                Channel.is_active == True,
            )
        )
        channels = result.scalars().all()

        total_updated = 0
        total_errors = 0
        details = []

        for channel in channels:
            try:
                r = await sync_channel_pricing(db, channel)
                total_updated += r["updated"]
                if r["error"]:
                    total_errors += 1
                if r["updated"] > 0 or r["error"]:
                    details.append({"channel": channel.name, **r})
            except Exception as e:
                total_errors += 1
                logger.error(f"Pricing sync error for {channel.name}: {e}")

        await db.commit()

        if total_updated > 0 or total_errors > 0:
            logger.info(f"Pricing sync completed: updated={total_updated}, errors={total_errors}")

        published_sync = await sync_published_model_pricing(db)
        await db.commit()

        return {
            "synced_channels": len(channels),
            "updated": total_updated,
            "errors": total_errors,
            "details": details,
            "published_models_updated": published_sync["updated"],
            "published_models_skipped": published_sync["skipped"],
        }


async def sync_pricing(db: AsyncSession | None = None) -> dict:
    """兼容旧接口：对所有渠道用本地默认表补齐价格为 0 的模型"""
    close_db = False
    if db is None:
        from app.database import async_session
        db = async_session()
        close_db = True

    try:
        result = await db.execute(select(ChannelModel))
        models = result.scalars().all()

        updated = 0
        skipped = 0

        for cm in models:
            pricing = get_default_pricing(cm.model_name) or get_default_pricing(cm.upstream_model)
            if not pricing:
                skipped += 1
                continue
            inp, out = pricing
            if cm.input_price == 0.0 and cm.output_price == 0.0:
                cm.input_price = inp
                cm.output_price = out
                if not cm.price_source:
                    cm.price_source = "default"
                updated += 1
            else:
                skipped += 1

        await db.flush()
        if close_db:
            await db.commit()
        return {"updated": updated, "skipped": skipped}
    finally:
        if close_db:
            await db.close()


async def pricing_sync_job():
    """定时任务入口：先同步开启了上游价格同步的渠道，再用默认表兜底"""
    try:
        # 1. 上游实时同步
        await sync_all_channel_pricing()
        # 2. 默认表兜底
        async with async_session() as db:
            await sync_pricing(db)
            await db.commit()
    except Exception as e:
        logger.error(f"Pricing sync job failed: {e}")
