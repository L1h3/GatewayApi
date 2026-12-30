"""模型预配置管理 - 管理一个对外模型ID对应的多个渠道配置及切换顺序"""
import time
import uuid
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, distinct
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.auth import require_super_admin
from app.core.router import ChannelRouter
from app.models.user import User
from app.models.channel import Channel, ChannelModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/model-presets", tags=["模型预配置"])


@router.get("")
async def list_model_presets(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取所有模型的预配置概览（每个对外模型ID及其关联渠道数量和状态）"""
    result = await db.execute(
        select(ChannelModel)
        .join(Channel)
        .where(ChannelModel.is_active == True, Channel.is_active == True)
        .options(selectinload(ChannelModel.channel))
        .order_by(ChannelModel.model_name, ChannelModel.fallback_priority.asc())
    )
    all_cms = result.scalars().all()

    # 按 model_name 分组
    models_map: dict[str, dict] = {}
    for cm in all_cms:
        name = cm.model_name
        if name not in models_map:
            models_map[name] = {
                "model_name": name,
                "total_channels": 0,
                "active": 0,
                "degraded": 0,
                "down": 0,
                "status": "available",
            }
        models_map[name]["total_channels"] += 1
        ch_status = cm.channel.status
        if ch_status == "active":
            models_map[name]["active"] += 1
        elif ch_status == "degraded":
            models_map[name]["degraded"] += 1
        else:
            models_map[name]["down"] += 1

    # 计算整体状态
    for info in models_map.values():
        if info["active"] == 0 and info["degraded"] == 0:
            info["status"] = "all_down"
        elif info["active"] == 0:
            info["status"] = "degraded"
        else:
            info["status"] = "available"

    return list(models_map.values())


@router.get("/{model_name}")
async def get_model_preset(
    model_name: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取某模型的详细预配置：所有关联渠道及切换顺序"""
    return await ChannelRouter.check_model_availability(db, model_name)


@router.put("/{model_name}/order")
async def update_channel_order(
    model_name: str,
    data: list[dict],
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新某模型的渠道切换顺序

    Body: [{"channel_model_id": "xxx", "fallback_priority": 0}, ...]
    """
    result = await db.execute(
        select(ChannelModel)
        .where(ChannelModel.model_name == model_name)
    )
    cms = {cm.id: cm for cm in result.scalars().all()}

    updated = 0
    for item in data:
        cm_id = item.get("channel_model_id")
        priority = item.get("fallback_priority", 0)
        if cm_id in cms:
            cms[cm_id].fallback_priority = priority
            updated += 1

    await db.flush()
    return {"message": f"已更新 {updated} 个渠道的切换顺序", "model_name": model_name}


@router.post("/{model_name}/add-channel")
async def add_channel_to_model(
    model_name: str,
    data: dict,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """为某模型添加一个渠道映射

    Body: {
        "channel_id": "xxx",
        "upstream_model": "gpt-4o",
        "fallback_priority": 1,
        "input_price": 5.0,
        "output_price": 15.0
    }
    """
    channel_id = data.get("channel_id")
    if not channel_id:
        raise HTTPException(status_code=400, detail="缺少 channel_id")

    # 验证渠道存在
    ch_result = await db.execute(select(Channel).where(Channel.id == channel_id))
    channel = ch_result.scalar_one_or_none()
    if not channel:
        raise HTTPException(status_code=404, detail="渠道不存在")

    # 检查是否已存在
    existing = await db.execute(
        select(ChannelModel).where(
            ChannelModel.channel_id == channel_id,
            ChannelModel.model_name == model_name,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail=f"渠道 {channel.name} 已配置了模型 {model_name}")

    cm = ChannelModel(
        id=str(uuid.uuid4()),
        channel_id=channel_id,
        model_name=model_name,
        upstream_model=data.get("upstream_model", model_name),
        fallback_priority=data.get("fallback_priority", 0),
        input_price=data.get("input_price", 0),
        output_price=data.get("output_price", 0),
    )
    db.add(cm)
    await db.flush()

    return {
        "message": f"已将渠道 {channel.name} 添加到模型 {model_name}",
        "channel_model_id": cm.id,
        "fallback_priority": cm.fallback_priority,
    }


@router.delete("/{model_name}/channels/{channel_model_id}")
async def remove_channel_from_model(
    model_name: str,
    channel_model_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """从某模型移除一个渠道映射"""
    result = await db.execute(
        select(ChannelModel).where(
            ChannelModel.id == channel_model_id,
            ChannelModel.model_name == model_name,
        )
    )
    cm = result.scalar_one_or_none()
    if not cm:
        raise HTTPException(status_code=404, detail="渠道模型映射不存在")

    await db.delete(cm)
    await db.flush()
    return {"message": "已移除"}


@router.post("/{model_name}/test")
async def test_model_failover(
    model_name: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """测试某模型的故障切换链路 - 按顺序逐个测试所有渠道"""
    from app.providers import get_provider

    result = await db.execute(
        select(ChannelModel)
        .join(Channel)
        .where(
            ChannelModel.model_name == model_name,
            ChannelModel.is_active == True,
            Channel.is_active == True,
        )
        .options(selectinload(ChannelModel.channel))
        .order_by(ChannelModel.fallback_priority.asc(), Channel.priority.desc())
    )
    channel_models = result.scalars().all()

    if not channel_models:
        raise HTTPException(status_code=404, detail=f"模型 {model_name} 没有配置任何渠道")

    results = []
    for cm in channel_models:
        provider = get_provider(cm.channel, cm)
        start = time.time()
        try:
            await provider.chat_completions({
                "model": cm.model_name,
                "messages": [{"role": "user", "content": "hi"}],
                # 思考模型需要为思考预留 token，否则探活必然空正文
                "max_tokens": 512,
            })
            latency = int((time.time() - start) * 1000)
            results.append({
                "fallback_priority": cm.fallback_priority,
                "channel_name": cm.channel.name,
                "channel_id": cm.channel.id,
                "upstream_model": cm.upstream_model,
                "status": "ok",
                "latency_ms": latency,
                "error": None,
            })
        except Exception as e:
            latency = int((time.time() - start) * 1000)
            results.append({
                "fallback_priority": cm.fallback_priority,
                "channel_name": cm.channel.name,
                "channel_id": cm.channel.id,
                "upstream_model": cm.upstream_model,
                "status": "error",
                "latency_ms": latency,
                "error": str(e),
            })

    ok_count = sum(1 for r in results if r["status"] == "ok")
    return {
        "model_name": model_name,
        "total_channels": len(results),
        "available": ok_count,
        "failed": len(results) - ok_count,
        "results": results,
    }
