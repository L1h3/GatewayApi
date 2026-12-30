"""渠道官方余额同步。

只为已明确适配、并提供稳定余额接口的渠道请求数据；绝不把页面访问或通用 URL 猜测
当成余额同步机制。余额数值始终保留上游原始单位。
"""
from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import httpx
from sqlalchemy import select

from app.config import now_shanghai
from app.core.channel_balance import (
    BALANCE_ACCOUNT_TYPE_SELF_HOSTED,
    BALANCE_MONITORING_API_SYNC,
    refresh_channel_balance,
)
from app.database import async_session
from app.models.channel import Channel

logger = logging.getLogger(__name__)


def _is_dmx_channel(channel: Channel) -> bool:
    base_url = str(getattr(channel, "base_url", "") or "").lower()
    return "dmxapi.cn" in base_url or "dmxapi.com" in base_url


def _is_vidu_channel(channel: Channel) -> bool:
    """Vidu 原生媒体渠道使用独立的积分查询接口。"""
    provider = str(getattr(channel, "provider", "") or "").strip().lower()
    base_url = str(getattr(channel, "base_url", "") or "").lower()
    return provider == "vidu" or "api.vidu.cn" in base_url


def supports_balance_api_sync(channel: Channel) -> bool:
    """返回当前版本已正式适配余额 API 的渠道类型。

    注意：不能因某个上游有猜测到的 billing URL 就标记为可自动同步；没有完成
    文档、鉴权、字段和单位验证的渠道必须使用人工维护或不监控。
    """
    if getattr(channel, "balance_account_type", None) == BALANCE_ACCOUNT_TYPE_SELF_HOSTED:
        return False
    return _is_dmx_channel(channel) or _is_vidu_channel(channel)


async def query_upstream_balance(channel: Channel) -> dict:
    """查询一个已适配渠道的官方余额；失败时不修改已保存余额。"""
    if not supports_balance_api_sync(channel):
        return {
            "status": "error",
            "message": "当前渠道尚未接入官方余额接口，请使用人工维护或关闭余额监控",
            "balance": None,
        }

    if _is_vidu_channel(channel):
        return await _query_vidu_credits(channel)

    extra_config = getattr(channel, "extra_config", None) or {}
    system_token = (
        extra_config.get("dmx_system_token")
        or extra_config.get("system_token")
        or extra_config.get("access_token")
        or getattr(channel, "api_key", "")
        or ""
    )
    system_token = str(system_token).strip()
    user_id = (
        extra_config.get("dmx_user_id")
        or extra_config.get("rix_api_user")
        or extra_config.get("user_id")
    )
    if not system_token:
        return {"status": "error", "message": "DMX 渠道缺少系统令牌，无法查询余额", "balance": None}
    if not user_id:
        return {
            "status": "error",
            "message": "DMX 渠道缺少用户 ID，请在额外配置中填写 dmx_user_id 或 rix_api_user",
            "balance": None,
        }

    # DMX 的管理端余额接口与模型调用接口的认证格式不同：官方文档要求直接
    # 传递「系统令牌」，而非 OpenAI 风格的 ``Bearer <API Key>``。
    headers = {
        "Accept": "application/json",
        "Authorization": system_token,
        "Dmx-Api-User": str(user_id),
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get("https://www.dmxapi.cn/api/user/self", headers=headers)
            resp.raise_for_status()
            data = resp.json()
        quota = ((data or {}).get("data") or {}).get("quota")
        if quota is None:
            return {"status": "error", "message": "DMX 返回中缺少 quota 字段", "balance": None, "raw": data}
        return {
            "status": "ok",
            # DMX quota 的官方换算单位为人民币。余额展示、阈值及持久化均使用
            # 两位小数，并按财务习惯四舍五入（而非 Python 默认的银行家舍入）。
            "balance": float(
                (Decimal(str(quota)) / Decimal("500000")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            ),
            "unit": "CNY",
            "raw": data,
        }
    except Exception as exc:
        return {"status": "error", "message": f"DMX 余额查询失败: {exc}", "balance": None}


async def _query_vidu_credits(channel: Channel) -> dict:
    """查询 Vidu 官方积分；积分与人民币成本分开保存和展示。"""
    api_key = str(getattr(channel, "api_key", "") or "").strip()
    if not api_key:
        return {"status": "error", "message": "Vidu 渠道缺少 API Key，无法查询积分", "balance": None}

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Token {api_key}",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get("https://api.vidu.cn/ent/v2/credits", headers=headers)
            resp.raise_for_status()
            data = resp.json()

        # 官方响应以 remains 按资源包类型汇总可用积分；同时兼容早期的
        # 顶层 / data.credit_remain 返回格式。不要把 packages 再次相加，
        # packages 只是 remains 的明细，重复累加会把余额算高。
        payload = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else data
        credits = payload.get("credit_remain") if isinstance(payload, dict) else None
        breakdown: dict[str, float] | None = None
        if credits is None and isinstance(payload, dict):
            remains = payload.get("remains") or payload.get("remaining_credits")
            if isinstance(remains, list):
                breakdown = {}
                credit_values = []
                for item in remains:
                    if not isinstance(item, dict) or item.get("credit_remain") is None:
                        continue
                    value = float(item["credit_remain"])
                    credit_values.append(value)
                    resource_type = str(item.get("type") or "other").strip().lower() or "other"
                    breakdown[resource_type] = breakdown.get(resource_type, 0.0) + value
                if credit_values:
                    credits = sum(float(value) for value in credit_values)
                else:
                    breakdown = None
        if credits is None:
            return {
                "status": "error",
                "message": "Vidu 返回中缺少 credit_remain 字段",
                "balance": None,
                "raw": data,
            }
        return {
            "status": "ok",
            "balance": float(credits),
            "unit": "积分",
            "breakdown": breakdown,
            "raw": data,
        }
    except Exception as exc:
        return {"status": "error", "message": f"Vidu 积分查询失败: {exc}", "balance": None}


async def refresh_official_balance(channel: Channel) -> dict:
    """查询并保存单一渠道的官方余额，保留最后一次成功的数值。"""
    channel.balance_last_sync_attempt_at = now_shanghai()
    info = await query_upstream_balance(channel)
    if info.get("status") == "ok" and info.get("balance") is not None:
        channel.reported_balance = float(info["balance"])
        channel.balance_unit = str(info.get("unit") or channel.balance_unit or "CNY")
        channel.balance_breakdown = info.get("breakdown") if isinstance(info.get("breakdown"), dict) else None
        channel.reported_balance_currency = channel.balance_unit
        channel.reported_balance_source = "api_sync"
        channel.reported_balance_updated_at = now_shanghai()
        channel.balance_sync_error = None
        refresh_channel_balance(channel)
    else:
        channel.balance_sync_error = str(info.get("message") or "余额同步失败")[:500]
        refresh_channel_balance(channel)
    return info


async def sync_due_channel_balances() -> dict:
    """同步到期的官方余额，实际频率由每个渠道的 balance_sync_interval_seconds 决定。"""
    now = now_shanghai()
    result = {"checked": 0, "synced": 0, "failed": 0, "skipped": 0}
    async with async_session() as db:
        rows = await db.execute(
            select(Channel).where(Channel.balance_monitoring_mode == BALANCE_MONITORING_API_SYNC)
        )
        channels = rows.scalars().all()
        for channel in channels:
            if not supports_balance_api_sync(channel):
                result["skipped"] += 1
                continue

            interval = max(300, int(getattr(channel, "balance_sync_interval_seconds", 1800) or 1800))
            last_success: datetime | None = getattr(channel, "reported_balance_updated_at", None)
            if last_success and (now - last_success).total_seconds() < interval:
                result["skipped"] += 1
                continue

            result["checked"] += 1
            info = await refresh_official_balance(channel)
            if info.get("status") == "ok":
                result["synced"] += 1
            else:
                result["failed"] += 1
                logger.warning("Balance sync failed for channel %s: %s", channel.name, info.get("message"))
        await db.commit()
    return result
