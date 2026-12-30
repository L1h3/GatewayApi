"""WebSocket 中继 — 支持 OpenAI Realtime API

将客户端 WebSocket 连接代理到上游供应商，
支持双向音频/文本流。
"""

import json
import logging

import httpx
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.upstream_headers import bearer_auth_headers
from app.core.model_availability import mark_model_all_channels_unavailable
from app.database import async_session
from app.models.api_key import ApiKey
from app.models.channel import Channel, ChannelModel
from app.config import now_shanghai

logger = logging.getLogger(__name__)
router = APIRouter()


async def _auth_ws(token: str) -> ApiKey | None:
    """WebSocket 认证(无法用 Depends)"""
    from datetime import datetime, timezone
    async with async_session() as db:
        result = await db.execute(
            select(ApiKey)
            .where(ApiKey.key == token, ApiKey.is_active == True)
            .options(selectinload(ApiKey.organization), selectinload(ApiKey.user))
        )
        api_key = result.scalar_one_or_none()
        if not api_key:
            return None
        if api_key.expires_at and api_key.expires_at < now_shanghai():
            return None
        return api_key


async def _pick_ws_channel(model: str) -> tuple[Channel, ChannelModel] | None:
    """为 WebSocket 选择渠道"""
    async with async_session() as db:
        result = await db.execute(
            select(ChannelModel)
            .join(Channel)
            .where(
                ChannelModel.model_name == model,
                ChannelModel.is_active == True,
                Channel.is_active == True,
                Channel.status != "down",
            )
            .options(selectinload(ChannelModel.channel))
            .order_by(ChannelModel.fallback_priority.asc())
            .limit(1)
        )
        cm = result.scalar_one_or_none()
        if cm:
            return cm.channel, cm
    return None


@router.websocket("/v1/realtime")
async def realtime_proxy(
    websocket: WebSocket,
    model: str = Query(default="gpt-4o-realtime-preview"),
    token: str = Query(default=""),
):
    """OpenAI Realtime API WebSocket 代理"""
    # 认证
    if not token:
        # 尝试从 header 获取
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]

    if not token:
        await websocket.close(code=4001, reason="Missing API key")
        return

    api_key = await _auth_ws(token)
    if not api_key:
        await websocket.close(code=4001, reason="Invalid API key")
        return

    # 选择渠道
    channel_info = await _pick_ws_channel(model)
    if not channel_info:
        async with async_session() as db:
            await mark_model_all_channels_unavailable(db, model, "无可用渠道")
        await websocket.close(code=4004, reason=f"No available channel for model: {model}")
        return

    channel, channel_model = channel_info

    # 构造上游 WebSocket URL
    base = channel.base_url.rstrip("/")
    if "openai.com" in base:
        upstream_url = f"wss://api.openai.com/v1/realtime?model={channel_model.upstream_model}"
    else:
        ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
        upstream_url = f"{ws_base}/v1/realtime?model={channel_model.upstream_model}"

    await websocket.accept()

    import websockets

    try:
        extra_headers = bearer_auth_headers(channel.api_key, content_type=None)
        extra_headers["OpenAI-Beta"] = "realtime=v1"

        async with websockets.connect(upstream_url, extra_headers=extra_headers) as upstream_ws:
            import asyncio

            async def client_to_upstream():
                try:
                    while True:
                        data = await websocket.receive_text()
                        await upstream_ws.send(data)
                except WebSocketDisconnect:
                    pass

            async def upstream_to_client():
                try:
                    async for message in upstream_ws:
                        await websocket.send_text(message)
                except Exception:
                    pass

            await asyncio.gather(client_to_upstream(), upstream_to_client())

    except ImportError:
        # websockets 库未安装，返回错误
        await websocket.send_text(json.dumps({
            "error": {"message": "WebSocket relay requires 'websockets' package", "type": "server_error"}
        }))
        await websocket.close(code=4500)
    except Exception as e:
        logger.error(f"WebSocket relay error: {e}")
        try:
            await websocket.close(code=4500, reason=str(e)[:120])
        except Exception:
            pass
