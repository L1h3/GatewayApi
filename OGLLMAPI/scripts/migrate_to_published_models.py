#!/usr/bin/env python3
"""将现有 ChannelModel 数据迁移到 PublishedModel + ModelProvider 架构

用法（在容器内或本地运行）:
  python scripts/migrate_to_published_models.py

原理:
  1. 按 model_name 聚合所有 ChannelModel
  2. 每个唯一 model_name 创建一个 PublishedModel（取第一个非零价格）
  3. 每个 ChannelModel 创建一个 ModelProvider（保留 channel_id 和 upstream_model）

此脚本是幂等的 — 重复运行不会产生重复数据。
"""

import asyncio
import sys
import os
import uuid

# 让脚本能找到 app 模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select
from app.database import engine, async_session, Base
from app.models.channel import Channel, ChannelModel
from app.models.published_model import PublishedModel, ModelProvider


def infer_category(model_name: str) -> str:
    name = model_name.lower()
    if any(k in name for k in ("embedding", "embed")):
        return "embedding"
    if any(k in name for k in ("dall-e", "stable-diffusion", "midjourney", "imagen", "image")):
        return "image"
    if any(k in name for k in ("tts", "whisper", "speech", "audio")):
        return "audio"
    return "chat"


def infer_context_length(model_name: str) -> int:
    name = model_name.lower()
    if "claude" in name:
        return 200000
    if any(k in name for k in ("gpt-4", "gpt-5", "grok-4")):
        return 128000
    if "gemini" in name:
        return 128000
    if "deepseek" in name:
        return 64000
    if "grok-3" in name:
        return 131072
    return 8000


async def migrate():
    # 确保新表已创建
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as db:
        # 检查是否已有 PublishedModel 数据
        existing = await db.execute(select(PublishedModel).limit(1))
        if existing.scalar_one_or_none():
            print("PublishedModel 表已有数据，跳过迁移（幂等检查）")
            print("如需重新迁移，请先清空 published_models 和 model_providers 表")
            return

        # 加载所有 ChannelModel
        result = await db.execute(
            select(ChannelModel)
            .where(ChannelModel.is_active == True)
            .options()
        )
        all_cms = result.scalars().all()
        print(f"找到 {len(all_cms)} 条 ChannelModel 记录")

        if not all_cms:
            print("没有数据需要迁移")
            return

        # 按 model_name 分组
        groups: dict[str, list[ChannelModel]] = {}
        for cm in all_cms:
            groups.setdefault(cm.model_name, []).append(cm)

        print(f"聚合为 {len(groups)} 个唯一模型")

        # 创建 PublishedModel 和 ModelProvider
        created_models = 0
        created_providers = 0

        for model_name, cms in groups.items():
            # 取最高价格作为发布价格（避免用 0）
            best_input = max(cm.input_price for cm in cms)
            best_output = max(cm.output_price for cm in cms)

            pm = PublishedModel(
                id=str(uuid.uuid4()),
                model_id=model_name,
                display_name=model_name,
                category=infer_category(model_name),
                input_price=best_input,
                output_price=best_output,
                context_length=infer_context_length(model_name),
                is_published=True,  # 现有模型默认发布
            )
            db.add(pm)
            created_models += 1

            # 为每个 ChannelModel 创建 ModelProvider
            for cm in cms:
                mp = ModelProvider(
                    id=str(uuid.uuid4()),
                    published_model_id=pm.id,
                    channel_id=cm.channel_id,
                    upstream_model=cm.upstream_model,
                    priority=cm.fallback_priority,
                    is_active=cm.is_active,
                )
                db.add(mp)
                created_providers += 1

        await db.commit()
        print(f"\n迁移完成:")
        print(f"  创建 PublishedModel: {created_models} 条")
        print(f"  创建 ModelProvider:  {created_providers} 条")
        print(f"\n现在可以在管理后台的「模型管理」页面查看和管理这些模型了。")


if __name__ == "__main__":
    asyncio.run(migrate())
