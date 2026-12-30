"""渠道模型目录校验。

定期从上游 ``/v1/models`` 读取模型 ID，只校验管理员已纳入目录管理的
渠道模型是否仍可见。上游目录中出现的新 ID 不会被自动写入本地；管理员
需要先在后台浏览目录，再明确选择需要导入的模型。
"""

import logging
import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models.channel import Channel, ChannelModel
from app.core.upstream_headers import bearer_auth_headers
from app.config import now_shanghai

logger = logging.getLogger(__name__)

# 连续多次成功同步都未发现，才认为该渠道模型目录已下线。一次同步异常只会提示待核对。
MODEL_CATALOG_MISSING_THRESHOLD = 3

# 通用模型同步只支持暴露 OpenAI 兼容 /v1/models 的适配器。原生媒体、
# Anthropic 与 Gemini 的模型发现接口均不等价，不能发起错误的通用请求。
MODEL_LIST_SYNC_COMPATIBLE_PROVIDERS = {
    "openai", "custom", "google", "deepseek", "siliconflow", "zhipu", "qwen",
    "moonshot", "baichuan", "minimax", "yi", "ollama", "vllm",
}
MODEL_SYNC_PROVIDER_LABELS = {
    "vidu": "Vidu",
    "kling": "Kling",
    "anthropic": "Anthropic",
    "gemini": "Gemini",
    "azure": "Azure OpenAI",
}


def _catalog_capability(
    channel_or_provider: Channel | str | None,
    model_catalog_enabled: bool | None = None,
) -> tuple[str | None, bool]:
    """取得适配器与渠道明确确认过的上游目录能力。"""
    # 除 ORM Channel 外，后台测试与少量调用点会传入只带 provider 的轻量对象。
    # 用属性判断保持兼容，同时不会把余额类型误当作目录能力。
    if not isinstance(channel_or_provider, str) and hasattr(channel_or_provider, "provider"):
        return (
            getattr(channel_or_provider, "provider"),
            getattr(channel_or_provider, "model_catalog_enabled", None) is not False,
        )
    return channel_or_provider, model_catalog_enabled is not False


def supports_model_auto_sync(
    channel_or_provider: Channel | str | None,
    model_catalog_enabled: bool | None = None,
) -> bool:
    """渠道是否能通过通用 ``/v1/models`` 浏览并校验模型目录。

    OpenAI 兼容只是必要条件；管理员还必须确认该具体渠道确实暴露此接口。
    """
    provider, enabled = _catalog_capability(channel_or_provider, model_catalog_enabled)
    return enabled and str(provider or "").strip().lower() in MODEL_LIST_SYNC_COMPATIBLE_PROVIDERS


def model_auto_sync_unsupported_message(
    channel_or_provider: Channel | str | None,
    model_catalog_enabled: bool | None = None,
) -> str:
    """给后台与管理员展示的稳定中文说明，避免泄露无意义的原始 404。"""
    provider, enabled = _catalog_capability(channel_or_provider, model_catalog_enabled)
    if not enabled:
        return "当前渠道未启用上游模型目录（GET /v1/models），请手动维护渠道模型"
    raw_name = str(provider or "").strip()
    name = MODEL_SYNC_PROVIDER_LABELS.get(raw_name.lower(), raw_name or "该")
    return f"{name} 原生适配器不支持通用 /v1/models 自动同步，请手动维护渠道模型"


async def fetch_upstream_models(base_url: str, api_key: str, timeout: int = 30) -> list[str]:
    """从上游 /v1/models 接口拉取可用模型列表"""
    url = base_url.rstrip("/")
    if url.endswith("/v1"):
        url = f"{url}/models"
    else:
        url = f"{url}/v1/models"

    async with httpx.AsyncClient(timeout=float(timeout)) as client:
        resp = await client.get(url, headers=bearer_auth_headers(api_key, content_type=None))
        resp.raise_for_status()
        data = resp.json().get("data", [])
        return [item["id"] for item in data if item.get("id")]


async def sync_channel_models(db: AsyncSession, channel: Channel) -> dict:
    """对单个渠道执行目录校验。

    安全机制：
    - 上游返回空列表或模型数异常下降时，不更新任何目录缺失状态
    - 首次、第二次缺失仅标记“待核对”，仍可路由
    - 连续三次成功同步缺失才隔离当前渠道模型；不会删除数据或影响其他渠道

    不会自动导入新模型、创建已发布模型、推测调用档案或写入成本。
    """
    if not supports_model_auto_sync(channel):
        raise ValueError(model_auto_sync_unsupported_message(channel))

    upstream_ids = await fetch_upstream_models(
        channel.base_url, channel.api_key, channel.timeout_seconds or 30
    )
    return await _apply_channel_model_sync(db, channel, upstream_ids)


async def preview_channel_model_catalog(db: AsyncSession, channel: Channel) -> dict:
    """只读浏览上游模型目录，供管理员选择需要导入的模型。"""
    if not supports_model_auto_sync(channel):
        raise ValueError(model_auto_sync_unsupported_message(channel))

    upstream_ids = await fetch_upstream_models(
        channel.base_url, channel.api_key, channel.timeout_seconds or 30,
    )
    upstream_set = {str(item).strip() for item in upstream_ids if str(item).strip()}
    result = await db.execute(
        select(ChannelModel.upstream_model).where(ChannelModel.channel_id == channel.id)
    )
    existing_ids = {str(item).strip() for item in result.scalars().all() if str(item).strip()}
    candidates = sorted(upstream_set - existing_ids, key=str.lower)
    tracked_ids = {
        str(item).strip()
        for item in (await db.execute(
            select(ChannelModel.upstream_model).where(
                ChannelModel.channel_id == channel.id,
                ChannelModel.availability_tracking == True,
            )
        )).scalars().all()
        if str(item).strip()
    }

    # 目录阅读接口最多返回 2,000 个候选项，避免异常上游返回造成管理端卡顿；
    # 正常渠道仍可通过搜索和分批导入完成维护。
    candidate_limit = 2000
    return {
        "upstream_total": len(upstream_set),
        "recorded_total": len(existing_ids),
        "tracked_total": len(tracked_ids),
        "existing_in_upstream": len(existing_ids & upstream_set),
        "candidate_total": len(candidates),
        "candidates": candidates[:candidate_limit],
        "truncated": len(candidates) > candidate_limit,
    }


async def import_selected_catalog_models(
    db: AsyncSession,
    channel: Channel,
    selected_model_ids: list[str],
    *,
    upstream_ids: list[str] | None = None,
) -> dict:
    """将管理员在目录中明确勾选的模型导入渠道库存。

    导入只创建渠道模型记录，不创建已发布模型或路由绑定；成本、计费单位、
    调用档案均保持待人工确认状态。
    """
    if not supports_model_auto_sync(channel):
        raise ValueError(model_auto_sync_unsupported_message(channel))

    selected = list(dict.fromkeys(
        str(item).strip() for item in selected_model_ids if str(item).strip()
    ))
    if not selected:
        return {"imported": 0, "skipped": 0, "message": "未选择需要导入的模型"}
    if len(selected) > 100:
        raise ValueError("每次最多导入 100 个模型，请分批确认")

    if upstream_ids is None:
        upstream_ids = await fetch_upstream_models(
            channel.base_url, channel.api_key, channel.timeout_seconds or 30,
        )
    upstream_set = {str(item).strip() for item in upstream_ids if str(item).strip()}
    unavailable = [item for item in selected if item not in upstream_set]
    if unavailable:
        preview = "、".join(unavailable[:5])
        suffix = " 等" if len(unavailable) > 5 else ""
        raise ValueError(f"以下模型已不在当前上游目录中，请重新浏览后选择：{preview}{suffix}")

    result = await db.execute(
        select(ChannelModel.upstream_model).where(ChannelModel.channel_id == channel.id)
    )
    existing_ids = {str(item).strip() for item in result.scalars().all() if str(item).strip()}
    now = now_shanghai()
    imported_ids: list[str] = []
    for model_id in selected:
        if model_id in existing_ids:
            continue
        # 多实例（api pod + scheduler）可能并发同步同一渠道：先查后插存在竞态。
        # 唯一索引兜底 + SAVEPOINT 逐行落库，撞唯一键说明另一实例已插入，跳过即可。
        try:
            async with db.begin_nested():
                db.add(ChannelModel(
                    channel_id=channel.id,
                    model_name=model_id,
                    upstream_model=model_id,
                    input_price=0.0,
                    output_price=0.0,
                    pricing_mode="token",
                    price_source=None,
                    fallback_priority=0,
                    availability_tracking=True,
                    availability_status="active",
                    availability_reason="从上游目录确认导入；待确认计费单位、渠道成本和调用档案",
                    last_seen_at=now,
                    missing_sync_count=0,
                ))
                await db.flush()
            imported_ids.append(model_id)
        except IntegrityError:
            continue

    return {
        "imported": len(imported_ids),
        "skipped": len(selected) - len(imported_ids),
        "models": imported_ids,
    }


async def _apply_channel_model_sync(db: AsyncSession, channel: Channel, upstream_ids: list[str]) -> dict:
    """用已拉取的目录校验本地已跟踪渠道模型，不自动导入未知模型。"""
    upstream_set = set(upstream_ids)
    now = now_shanghai()

    # 1. 查询该渠道已有的 ChannelModel
    result = await db.execute(
        select(ChannelModel).where(ChannelModel.channel_id == channel.id)
    )
    existing_models = result.scalars().all()
    existing_map: dict[str, ChannelModel] = {cm.upstream_model: cm for cm in existing_models}
    tracked_existing = {
        key: value for key, value in existing_map.items()
        if bool(getattr(value, "availability_tracking", False))
    }

    suspected = 0
    isolated = 0
    reactivated = 0
    unchanged = 0
    warnings: list[str] = []

    # 2. 安全检查：目录为空或大幅下降时，不做任何“缺失”状态变更。
    # 这项防护始终生效，不依赖旧版 sync_remove_stale 开关。
    skip_reconciliation = False
    if tracked_existing:
        if not upstream_set:
            skip_reconciliation = True
            msg = f"上游返回空模型列表，跳过目录缺失检查（当前 {len(tracked_existing)} 个受跟踪模型）"
            warnings.append(msg)
            logger.warning(f"Channel {channel.name}: {msg}")
        else:
            would_miss = len(tracked_existing) - len(tracked_existing.keys() & upstream_set)
            missing_ratio = would_miss / len(tracked_existing)
            if missing_ratio > 0.5 and would_miss > 3:
                skip_reconciliation = True
                msg = (f"上游模型目录减少 {would_miss}/{len(tracked_existing)} 个 "
                       f"({missing_ratio:.0%})，超过安全阈值 50%，跳过目录缺失检查")
                warnings.append(msg)
                logger.warning(f"Channel {channel.name}: {msg}")

    # 3. 仅刷新已纳入目录跟踪的模型。上游新 ID 仅计数，不写入本地。
    for model_id, cm in tracked_existing.items():
        if model_id not in upstream_set:
            continue
        was_isolated = cm.availability_status == "isolated"
        cm.availability_status = "active"
        cm.last_seen_at = now
        cm.missing_since = None
        cm.missing_sync_count = 0
        cm.availability_reason = None
        if not cm.is_active and was_isolated:
            cm.is_active = True
            reactivated += 1
        else:
            unchanged += 1

    # 4. 目录中缺失的模型：首次/第二次仅提示；连续三次成功同步未发现，才隔离该渠道映射。
    # 手工维护模型（availability_tracking=False）完全不参与这一判断。
    if not skip_reconciliation:
        for upstream_model, cm in tracked_existing.items():
            if upstream_model in upstream_set:
                continue
            cm.missing_sync_count = int(cm.missing_sync_count or 0) + 1
            cm.missing_since = cm.missing_since or now
            if cm.missing_sync_count >= MODEL_CATALOG_MISSING_THRESHOLD:
                if cm.availability_status != "isolated" or cm.is_active:
                    cm.availability_status = "isolated"
                    cm.is_active = False
                    cm.availability_reason = (
                        f"连续 {cm.missing_sync_count} 次成功同步未在上游目录中发现，已隔离当前渠道映射"
                    )
                    isolated += 1
            else:
                cm.availability_status = "suspect"
                cm.availability_reason = (
                    f"本次未在上游模型目录中发现（连续第 {cm.missing_sync_count} 次）；仍可路由，请核对"
                )
                suspected += 1

    # 5. 更新同步状态
    channel.last_synced_at = now
    unrecorded = len(upstream_set - set(existing_map))
    status_parts = [
        f"checked:{len(tracked_existing)}", f"unrecorded:{unrecorded}",
        f"suspected:{suspected}", f"isolated:{isolated}",
        f"reactivated:{reactivated}", f"unchanged:{unchanged}",
    ]
    if warnings:
        status_parts.append(f"WARN:{warnings[0][:100]}")
    channel.sync_status = ", ".join(status_parts)

    return {
        # 保留旧字段，保证旧前端或自动化脚本兼容；新目录校验不会自动新增模型。
        "added": 0,
        "checked": len(tracked_existing),
        "unrecorded": unrecorded,
        "deactivated": isolated,
        "suspected": suspected,
        "isolated": isolated,
        "reactivated": reactivated,
        "unchanged": unchanged,
        "warnings": warnings,
    }


async def sync_single_channel(channel_id: str) -> dict:
    """手动触发单渠道同步"""
    result = await _sync_channel_by_id(channel_id, force=True, require_auto_enabled=False)
    if result.get("missing"):
        return {"error": "渠道不存在"}
    if result.get("error"):
        return {"error": result.get("message") or "同步失败"}

    sync_result = result["result"]

    # 有变动时清除缓存
    if sync_result["added"] > 0 or sync_result["isolated"] > 0 or sync_result["reactivated"] > 0:
        try:
            from app.core.cache import invalidate_channel_cache
            invalidate_channel_cache()
        except Exception:
            pass

    return {
        "channel_id": result["channel_id"],
        "channel_name": result["channel_name"],
        **sync_result,
    }


async def sync_all_channels(force: bool = False) -> dict:
    """同步所有开启了自动同步的渠道

    Args:
        force: 为 True 时跳过间隔检查，立即同步所有渠道
    """
    async with async_session() as db:
        result = await db.execute(
            select(Channel.id).where(
                Channel.auto_sync_enabled == True,
                Channel.model_catalog_enabled == True,
                Channel.is_active == True,
            )
        )
        channel_ids = list(result.scalars().all())

    synced = 0
    skipped = 0
    errors = 0
    has_changes = False
    details = []

    for channel_id in channel_ids:
        result = await _sync_channel_by_id(channel_id, force=force)
        if result.get("skipped"):
            skipped += 1
            continue
        if result.get("error"):
            errors += 1
            continue
        synced += 1
        sync_result = result["result"]
        if sync_result["added"] > 0 or sync_result["isolated"] > 0 or sync_result["reactivated"] > 0:
            has_changes = True
            details.append({
                "channel": result["channel_name"],
                **sync_result,
            })

    # 有变动时清除缓存
    if has_changes:
        try:
            from app.core.cache import invalidate_channel_cache
            invalidate_channel_cache()
        except Exception:
            pass

    return {
        "synced": synced,
        "skipped": skipped,
        "errors": errors,
        "details": details,
    }


async def _sync_channel_by_id(
    channel_id: str,
    *,
    force: bool = False,
    require_auto_enabled: bool = True,
) -> dict:
    async with async_session() as db:
        conditions = [Channel.id == channel_id]
        if require_auto_enabled:
            conditions.extend([
                Channel.auto_sync_enabled == True,
                Channel.model_catalog_enabled == True,
                Channel.is_active == True,
            ])
        result = await db.execute(
            select(Channel).where(*conditions)
        )
        channel = result.scalar_one_or_none()
        if not channel:
            return {"skipped": True} if require_auto_enabled else {"missing": True}

        now = now_shanghai()
        if not force and channel.last_synced_at:
            elapsed = (now - channel.last_synced_at).total_seconds()
            if elapsed < (channel.sync_interval_seconds or 3600):
                return {"skipped": True}

        channel_info = {
            "id": channel.id,
            "name": channel.name,
            "provider": channel.provider,
            "model_catalog_enabled": channel.model_catalog_enabled,
            "base_url": channel.base_url,
            "api_key": channel.api_key,
            "timeout_seconds": channel.timeout_seconds or 30,
        }

    if not supports_model_auto_sync(channel_info["provider"], channel_info["model_catalog_enabled"]):
        message = model_auto_sync_unsupported_message(channel_info["provider"], channel_info["model_catalog_enabled"])
        async with async_session() as db:
            result = await db.execute(select(Channel).where(Channel.id == channel_id))
            channel = result.scalar_one_or_none()
            if channel:
                channel.auto_sync_enabled = False
                channel.last_synced_at = now_shanghai()
                channel.sync_status = message
                await db.commit()
        return {"error": True, "message": message, "channel_name": channel_info["name"]}

    try:
        upstream_ids = await fetch_upstream_models(
            channel_info["base_url"],
            channel_info["api_key"],
            channel_info["timeout_seconds"],
        )
    except Exception as e:
        async with async_session() as db:
            result = await db.execute(select(Channel).where(Channel.id == channel_id))
            channel = result.scalar_one_or_none()
            if channel:
                channel.last_synced_at = now_shanghai()
                channel.sync_status = f"error: {str(e)[:400]}"
                await db.commit()
        logger.error(f"Model sync failed for channel {channel_info['name']}: {e}")
        return {"error": True, "message": str(e), "channel_name": channel_info["name"]}

    async with async_session() as db:
        conditions = [Channel.id == channel_id]
        if require_auto_enabled:
            conditions.extend([
                Channel.auto_sync_enabled == True,
                Channel.model_catalog_enabled == True,
                Channel.is_active == True,
            ])
        result = await db.execute(select(Channel).where(*conditions))
        channel = result.scalar_one_or_none()
        if not channel:
            return {"skipped": True} if require_auto_enabled else {"missing": True}

        try:
            sync_result = await _apply_channel_model_sync(db, channel, upstream_ids)
            await db.commit()
            return {
                "channel_id": channel.id,
                "channel_name": channel.name,
                "result": sync_result,
            }
        except Exception as e:
            await db.rollback()
            result = await db.execute(select(Channel).where(Channel.id == channel_id))
            channel = result.scalar_one_or_none()
            if channel:
                channel.last_synced_at = now_shanghai()
                channel.sync_status = f"error: {str(e)[:400]}"
                await db.commit()
            logger.error(f"Model sync failed for channel {channel_info['name']}: {e}")
            return {"error": True, "message": str(e), "channel_name": channel_info["name"]}
