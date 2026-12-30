"""
Generic proxy helper for forwarding requests to upstream OpenAI-compatible providers.
Used by Files, Batch, and Assistants pass-through endpoints.
"""

import logging
from typing import Optional

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.upstream_headers import bearer_auth_headers
from app.core.user_errors import concise_model_error
from app.models.channel import Channel

logger = logging.getLogger(__name__)

# Timeout: generous for file uploads and long-running operations
_PROXY_TIMEOUT = httpx.Timeout(300.0, connect=15.0)

# Headers to NOT forward downstream or upstream
_HOP_BY_HOP = frozenset({
    "host", "connection", "keep-alive", "transfer-encoding",
    "te", "trailer", "upgrade", "proxy-authorization",
    "proxy-authenticate", "content-length",
})


async def _pick_channel(db: AsyncSession) -> Channel:
    """Pick the first active OpenAI-compatible channel."""
    result = await db.execute(
        select(Channel)
        .where(
            Channel.is_active == True,
            Channel.status != "down",
            Channel.provider.in_(["openai", "custom"]),
        )
        .order_by(Channel.priority.desc())
    )
    channel = result.scalars().first()
    if not channel:
        raise HTTPException(status_code=502, detail="No active upstream channel available")
    return channel


def _upstream_headers(channel: Channel, extra: Optional[dict] = None) -> dict:
    """Build headers for the upstream request."""
    headers = bearer_auth_headers(channel.api_key, content_type=None)
    if extra:
        headers.update(extra)
    return headers


async def proxy_request(
    request: Request,
    path: str,
    db: AsyncSession,
    *,
    extra_headers: Optional[dict] = None,
    override_method: Optional[str] = None,
) -> Response:
    """
    Forward an incoming request to the upstream provider and return its response.

    - Authenticates via API Key (caller is responsible for Depends(authenticate_api_key)).
    - Picks the best active channel.
    - Forwards method, path, query string, headers, and body.
    - Returns the upstream response (streaming for large / SSE responses).
    """
    channel = await _pick_channel(db)
    base_url = channel.base_url.rstrip("/")
    upstream_url = f"{base_url}{path}"

    # Preserve query string
    if request.url.query:
        upstream_url = f"{upstream_url}?{request.url.query}"

    method = (override_method or request.method).upper()
    headers = _upstream_headers(channel, extra_headers)

    # Forward content-type from the original request (important for multipart)
    content_type = request.headers.get("content-type")
    if content_type:
        headers["Content-Type"] = content_type

    body = await request.body()

    logger.info(f"Proxy {method} {upstream_url}")

    try:
        async with httpx.AsyncClient(timeout=_PROXY_TIMEOUT) as client:
            upstream_resp = await client.request(
                method,
                upstream_url,
                headers=headers,
                content=body if body else None,
            )
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Upstream request timed out")
    except httpx.RequestError as exc:
        logger.error(f"Proxy upstream error: {exc}")
        raise HTTPException(status_code=502, detail=concise_model_error(exc, "上游连接失败"))

    # Build response headers (skip hop-by-hop)
    resp_headers = {
        k: v for k, v in upstream_resp.headers.items()
        if k.lower() not in _HOP_BY_HOP
    }

    return Response(
        content=upstream_resp.content,
        status_code=upstream_resp.status_code,
        headers=resp_headers,
        media_type=upstream_resp.headers.get("content-type"),
    )


async def proxy_request_stream(
    request: Request,
    path: str,
    db: AsyncSession,
    *,
    extra_headers: Optional[dict] = None,
) -> StreamingResponse:
    """
    Streaming variant of proxy_request.
    Used for endpoints that may return SSE (e.g., run streaming).
    """
    channel = await _pick_channel(db)
    base_url = channel.base_url.rstrip("/")
    upstream_url = f"{base_url}{path}"

    if request.url.query:
        upstream_url = f"{upstream_url}?{request.url.query}"

    headers = _upstream_headers(channel, extra_headers)
    content_type = request.headers.get("content-type")
    if content_type:
        headers["Content-Type"] = content_type

    body = await request.body()

    logger.info(f"Proxy stream POST {upstream_url}")

    client = httpx.AsyncClient(timeout=_PROXY_TIMEOUT)

    try:
        upstream_resp = await client.send(
            client.build_request(
                "POST",
                upstream_url,
                headers=headers,
                content=body if body else None,
            ),
            stream=True,
        )
    except httpx.TimeoutException:
        await client.aclose()
        raise HTTPException(status_code=504, detail="Upstream request timed out")
    except httpx.RequestError as exc:
        await client.aclose()
        logger.error(f"Proxy stream upstream error: {exc}")
        raise HTTPException(status_code=502, detail=concise_model_error(exc, "上游连接失败"))

    resp_headers = {
        k: v for k, v in upstream_resp.headers.items()
        if k.lower() not in _HOP_BY_HOP
    }

    async def _stream():
        try:
            async for chunk in upstream_resp.aiter_bytes():
                yield chunk
        finally:
            await upstream_resp.aclose()
            await client.aclose()

    return StreamingResponse(
        _stream(),
        status_code=upstream_resp.status_code,
        headers=resp_headers,
        media_type=upstream_resp.headers.get("content-type", "application/json"),
    )
