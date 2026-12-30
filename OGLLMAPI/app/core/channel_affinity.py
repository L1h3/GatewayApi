"""渠道亲和性路由

基于请求特征(用户ID/API Key/会话ID)做一致性哈希，
让同一用户粘连到同一渠道，避免上下文碎片化。

缓存层级: 内存 LRU -> Redis -> 正常选择
"""

import hashlib
import logging
import time
from collections import OrderedDict
from typing import Optional

logger = logging.getLogger(__name__)

# 内存 LRU 缓存: affinity_key -> (channel_id, expire_at)
# 使用 OrderedDict 实现真正的 LRU 淘汰
_lru_cache: OrderedDict[str, tuple[str, float]] = OrderedDict()
_MAX_LRU_SIZE = 10000
_DEFAULT_TTL = 3600  # 1 小时


def _compute_affinity_key(user_id: str, model_name: str, group: str = "default") -> str:
    """计算亲和性 key"""
    raw = f"{group}:{user_id}:{model_name}"
    return f"affinity:{hashlib.md5(raw.encode()).hexdigest()}"


async def get_affinity_channel(
    user_id: str,
    model_name: str,
    group: str = "default",
) -> Optional[str]:
    """获取亲和渠道 ID（内存 -> Redis）"""
    key = _compute_affinity_key(user_id, model_name, group)

    # 1. 内存 LRU
    entry = _lru_cache.get(key)
    if entry:
        channel_id, expire_at = entry
        if time.time() < expire_at:
            _lru_cache.move_to_end(key)  # 标记为最近使用
            return channel_id
        del _lru_cache[key]

    # 2. Redis
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        channel_id = await redis.get(key)
        if channel_id:
            _lru_set(key, channel_id)
            return channel_id
    except Exception as e:
        logger.debug(f"Redis affinity operation failed: {e}")

    return None


async def set_affinity_channel(
    user_id: str,
    model_name: str,
    channel_id: str,
    group: str = "default",
    ttl: int = _DEFAULT_TTL,
):
    """记录亲和渠道"""
    key = _compute_affinity_key(user_id, model_name, group)

    # 内存
    _lru_set(key, channel_id, ttl)

    # Redis
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        await redis.set(key, channel_id, ex=ttl)
    except Exception as e:
        logger.debug(f"Redis affinity operation failed: {e}")


async def remove_affinity_channel(
    user_id: str,
    model_name: str,
    group: str = "default",
):
    """移除亲和(渠道故障时调用)"""
    key = _compute_affinity_key(user_id, model_name, group)
    _lru_cache.pop(key, None)
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        await redis.delete(key)
    except Exception as e:
        logger.debug(f"Redis affinity operation failed: {e}")


def _lru_set(key: str, channel_id: str, ttl: int = _DEFAULT_TTL):
    """写入内存 LRU（超容量时淘汰最久未使用的）"""
    # 如果 key 已存在，先删除再重新插入（移到末尾）
    if key in _lru_cache:
        del _lru_cache[key]

    if len(_lru_cache) >= _MAX_LRU_SIZE:
        # 先清除过期条目
        now = time.time()
        expired = [k for k, (_, exp) in _lru_cache.items() if exp < now]
        for k in expired:
            del _lru_cache[k]
        # 仍满则淘汰最久未使用的 10%（OrderedDict 头部）
        while len(_lru_cache) >= _MAX_LRU_SIZE:
            _lru_cache.popitem(last=False)

    _lru_cache[key] = (channel_id, time.time() + ttl)


async def get_affinity_stats() -> dict:
    """获取亲和缓存统计"""
    now = time.time()
    total = len(_lru_cache)
    active = sum(1 for _, (_, exp) in _lru_cache.items() if exp > now)
    return {
        "memory_total": total,
        "memory_active": active,
        "memory_expired": total - active,
        "max_size": _MAX_LRU_SIZE,
    }
