import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import require_super_admin
from app.models.user import User
from app.models.channel import ModelAlias
from app.schemas.schemas import ModelAliasCreate, ModelAliasUpdate, ModelAliasResponse

router = APIRouter(prefix="/model-aliases", tags=["模型别名"])


@router.get("", response_model=list[ModelAliasResponse])
async def list_model_aliases(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """获取所有模型别名"""
    result = await db.execute(select(ModelAlias).order_by(ModelAlias.alias))
    return result.scalars().all()


@router.post("", response_model=ModelAliasResponse)
async def create_model_alias(
    data: ModelAliasCreate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """创建模型别名"""
    # Check uniqueness
    existing = await db.execute(select(ModelAlias).where(ModelAlias.alias == data.alias))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"别名 '{data.alias}' 已存在")

    alias = ModelAlias(
        id=str(uuid.uuid4()),
        alias=data.alias,
        target_model=data.target_model,
        is_active=data.is_active,
    )
    db.add(alias)
    await db.flush()
    from app.core.cache import invalidate_alias_cache
    invalidate_alias_cache()
    return alias


@router.put("/{alias_id}", response_model=ModelAliasResponse)
async def update_model_alias(
    alias_id: str,
    data: ModelAliasUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """更新模型别名"""
    result = await db.execute(select(ModelAlias).where(ModelAlias.id == alias_id))
    alias = result.scalar_one_or_none()
    if not alias:
        raise HTTPException(status_code=404, detail="别名不存在")

    update_data = data.model_dump(exclude_unset=True)

    # Check uniqueness if alias name is being changed
    if "alias" in update_data and update_data["alias"] != alias.alias:
        existing = await db.execute(
            select(ModelAlias).where(ModelAlias.alias == update_data["alias"])
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail=f"别名 '{update_data['alias']}' 已存在")

    for field, value in update_data.items():
        setattr(alias, field, value)

    await db.flush()
    from app.core.cache import invalidate_alias_cache
    invalidate_alias_cache()
    return alias


@router.delete("/{alias_id}")
async def delete_model_alias(
    alias_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    """删除模型别名"""
    result = await db.execute(select(ModelAlias).where(ModelAlias.id == alias_id))
    alias = result.scalar_one_or_none()
    if not alias:
        raise HTTPException(status_code=404, detail="别名不存在")
    await db.delete(alias)
    from app.core.cache import invalidate_alias_cache
    invalidate_alias_cache()
    return {"message": "删除成功"}


async def resolve_model_alias(db: AsyncSession, model_name: str) -> str:
    """解析模型别名，返回实际模型名（带内存缓存，60s TTL）。"""
    from app.core.cache import alias_cache

    cache_key = f"alias:{model_name}"
    cached = alias_cache.get(cache_key)
    if cached is not None:
        return cached

    result = await db.execute(
        select(ModelAlias).where(
            ModelAlias.alias == model_name,
            ModelAlias.is_active == True,
        )
    )
    alias = result.scalar_one_or_none()
    resolved = alias.target_model if alias else model_name
    alias_cache.set(cache_key, resolved)
    return resolved
