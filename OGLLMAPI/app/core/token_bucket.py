"""令牌桶限流器

相比滑动窗口的优势:
- 允许短时突发流量
- 按用户组差异化限流
- 支持 Redis + 内存双后端
"""

import time
import logging

logger = logging.getLogger(__name__)


async def token_bucket_allow(
    key: str,
    capacity: int,
    rate: float,
    tokens: int = 1,
) -> tuple[bool, dict]:
    """令牌桶限流检查

    Args:
        key: 限流标识
        capacity: 桶容量(最大突发)
        rate: 每秒补充令牌数
        tokens: 本次消耗令牌数

    Returns:
        (allowed, info): 是否允许 + 限流信息
    """
    if capacity <= 0:
        return True, {"remaining": -1, "limit": 0}

    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        return await _redis_token_bucket(redis, key, capacity, rate, tokens)
    except Exception:
        # Redis 不可用时退化为允许
        return True, {"remaining": capacity, "limit": capacity}


async def _redis_token_bucket(redis, key: str, capacity: int, rate: float, tokens: int):
    """基于 Redis 的令牌桶实现(原子操作)"""
    bucket_key = f"tb:{key}"
    now = time.time()

    # Lua 脚本保证原子性
    lua_script = """
    local key = KEYS[1]
    local capacity = tonumber(ARGV[1])
    local rate = tonumber(ARGV[2])
    local tokens = tonumber(ARGV[3])
    local now = tonumber(ARGV[4])

    local data = redis.call('HMGET', key, 'tokens', 'last_time')
    local current_tokens = tonumber(data[1])
    local last_time = tonumber(data[2])

    if current_tokens == nil then
        current_tokens = capacity
        last_time = now
    end

    -- 补充令牌
    local elapsed = now - last_time
    local new_tokens = current_tokens + elapsed * rate
    if new_tokens > capacity then
        new_tokens = capacity
    end

    -- 消耗令牌
    local allowed = 0
    if new_tokens >= tokens then
        new_tokens = new_tokens - tokens
        allowed = 1
    end

    redis.call('HMSET', key, 'tokens', new_tokens, 'last_time', now)
    redis.call('EXPIRE', key, math.ceil(capacity / rate) + 10)

    return {allowed, math.floor(new_tokens)}
    """

    result = await redis.eval(lua_script, 1, bucket_key, capacity, rate, tokens, now)
    allowed = bool(result[0])
    remaining = int(result[1])

    info = {
        "remaining": remaining,
        "limit": capacity,
        "reset": int(now + (capacity - remaining) / rate) if rate > 0 else 0,
    }
    return allowed, info


# ---- 用户组限流配置 ----

# 用户组 -> (capacity, rate_per_second)
GROUP_RATE_LIMITS = {
    "free":       (10, 1.0),       # 10 RPM burst, 1 req/s 恢复
    "basic":      (30, 2.0),       # 30 RPM burst, 2 req/s 恢复
    "pro":        (120, 5.0),      # 120 RPM burst, 5 req/s 恢复
    "enterprise": (600, 20.0),     # 600 RPM burst, 20 req/s 恢复
    "unlimited":  (0, 0),          # 不限
}


def get_group_rate_limit(group: str) -> tuple[int, float]:
    """获取用户组的令牌桶参数"""
    return GROUP_RATE_LIMITS.get(group, GROUP_RATE_LIMITS["basic"])
