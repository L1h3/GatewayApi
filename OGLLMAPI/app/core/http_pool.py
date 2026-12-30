"""全局 httpx.AsyncClient 连接池

复用 TCP/TLS 连接，避免每次请求重新握手。
按 base_url 分组，每个上游服务一个长连接客户端。
"""

import asyncio
import logging
from typing import Optional
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

# base_url -> AsyncClient 映射
_clients: dict[str, httpx.AsyncClient] = {}
_lock = asyncio.Lock()

# 默认连接池参数
_POOL_LIMITS = httpx.Limits(
    max_connections=100,        # 单客户端最大连接数
    max_keepalive_connections=20,  # 保持活跃连接数
    keepalive_expiry=30,        # 空闲连接超时(秒)
)
_HTTP2_DISABLED_HOST_SUFFIXES = ("dmxapi.cn",)


def _should_use_http2(base_url: str) -> bool:
    host = (urlsplit(base_url).hostname or "").lower()
    if any(host == suffix or host.endswith(f".{suffix}") for suffix in _HTTP2_DISABLED_HOST_SUFFIXES):
        return False
    try:
        import h2  # noqa: F401
    except ImportError:
        return False
    return True


async def get_client(base_url: str, timeout: httpx.Timeout | None = None) -> httpx.AsyncClient:
    """获取指定 base_url 的共享 AsyncClient（连接复用）"""
    if base_url in _clients:
        client = _clients[base_url]
        if not client.is_closed:
            return client

    async with _lock:
        # 双重检查
        if base_url in _clients:
            client = _clients[base_url]
            if not client.is_closed:
                return client

        # HTTP/2 需要 h2 包，不可用时退化为 HTTP/1.1。部分聚合网关对长耗时
        # 图片请求的 HTTP/2 stream 稳定性较差，按域名固定使用 HTTP/1.1。
        use_http2 = _should_use_http2(base_url)

        client = httpx.AsyncClient(
            timeout=timeout or httpx.Timeout(120.0, connect=10.0),
            limits=_POOL_LIMITS,
            http2=use_http2,
        )
        _clients[base_url] = client
        logger.debug(f"Created pooled HTTP client for {base_url}")
        return client


async def close_all():
    """关闭所有客户端（应用关闭时调用）"""
    for url, client in _clients.items():
        try:
            await client.aclose()
        except Exception as e:
            logger.warning(f"Error closing HTTP client for {url}: {e}")
    _clients.clear()
    logger.info("All pooled HTTP clients closed")
