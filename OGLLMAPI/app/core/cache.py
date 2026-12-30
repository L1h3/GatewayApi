"""轻量级内存缓存层

为高频读取的数据（渠道列表、模型别名、系统配置）提供 TTL 缓存，
大幅减少每请求的 DB 查询次数。

缓存失效策略:
- TTL 过期自动失效
- 管理端写操作时主动失效
"""

import asyncio
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


class TTLCache:
    """简单的 TTL 内存缓存"""

    def __init__(self, default_ttl: int = 30):
        self._store: dict[str, tuple[Any, float]] = {}  # key -> (value, expire_at)
        self._default_ttl = default_ttl

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expire_at = entry
        if time.time() > expire_at:
            del self._store[key]
            return None
        return value

    def set(self, key: str, value: Any, ttl: int | None = None):
        self._store[key] = (value, time.time() + (ttl or self._default_ttl))

    def delete(self, key: str):
        self._store.pop(key, None)

    def clear(self):
        self._store.clear()

    def invalidate_prefix(self, prefix: str):
        """清除所有以 prefix 开头的 key"""
        keys = [k for k in self._store if k.startswith(prefix)]
        for k in keys:
            del self._store[k]


# ---- 全局缓存实例 ----
# 渠道缓存: model_name -> {"kind": "model_provider|channel_model", "ids": [...]}，TTL 30s
channel_cache = TTLCache(default_ttl=30)

# 模型别名缓存: alias -> target_model，TTL 60s
alias_cache = TTLCache(default_ttl=60)

# 系统配置缓存: config_key -> value，TTL 300s
config_cache = TTLCache(default_ttl=300)


def invalidate_channel_cache():
    """管理端修改渠道后调用"""
    channel_cache.clear()


def invalidate_alias_cache():
    """管理端修改别名后调用"""
    alias_cache.clear()


def invalidate_config_cache():
    """管理端修改配置后调用"""
    config_cache.clear()
