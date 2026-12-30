import asyncio
import time
from redis.asyncio import Redis

from app.config import get_settings

settings = get_settings()
_redis: Redis | None = None
_redis_loop: asyncio.AbstractEventLoop | None = None


async def get_redis() -> Redis:
    global _redis, _redis_loop
    loop = asyncio.get_running_loop()
    if _redis is not None and _redis_loop is not loop:
        try:
            await _redis.aclose()
        except Exception:
            pass
        _redis = None
        _redis_loop = None
    if _redis is None:
        _redis = Redis.from_url(settings.REDIS_URL, decode_responses=True)
        _redis_loop = loop
    return _redis


async def check_rate_limit(key: str, limit: int, window: int = 60) -> bool:
    """滑动窗口限流

    Args:
        key: 限流标识(如 api_key_id, org_id)
        limit: 窗口内最大请求数
        window: 窗口大小(秒)

    Returns:
        True = 允许, False = 被限流
    """
    if limit is None or int(limit) <= 0:
        return True

    redis = await get_redis()
    now = time.time()
    pipe = redis.pipeline()

    rate_key = f"rate:{key}"
    pipe.zremrangebyscore(rate_key, 0, now - window)
    pipe.zadd(rate_key, {str(now): now})
    pipe.zcard(rate_key)
    pipe.expire(rate_key, window)

    results = await pipe.execute()
    current_count = results[2]

    return current_count <= limit


async def get_rate_limit_info(key: str, limit: int, window: int = 60) -> dict:
    """获取限流信息用于响应头"""
    redis = await get_redis()
    now = time.time()
    rate_key = f"rate:{key}"

    await redis.zremrangebyscore(rate_key, 0, now - window)
    current = await redis.zcard(rate_key)
    remaining = max(0, limit - current)

    return {
        "X-RateLimit-Limit": str(limit),
        "X-RateLimit-Remaining": str(remaining),
        "X-RateLimit-Reset": str(int(now + window)),
    }


async def check_media_rate_limit(api_key, limit: int, window: int = 60) -> tuple[bool, str | None]:
    """对图片/视频生成做用户级共享限流。"""
    if limit is None or int(limit) <= 0:
        return True, None

    user_id = getattr(api_key, "user_id", None)
    scope_key = f"media:generate:user:{user_id}" if user_id else f"media:generate:key:{getattr(api_key, 'id', '')}"
    scope_label = "当前用户" if user_id else "当前 API Key"
    allowed = await check_rate_limit(scope_key, limit, window)
    return allowed, (None if allowed else scope_label)
