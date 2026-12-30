from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channel_balance import refresh_channel_balance
from app.models.channel import Channel
from app.models.channel_cost import ChannelCostLog
from app.config import now_shanghai


async def _load_channel_for_update(db: AsyncSession, channel_id: str) -> Channel | None:
    result = await db.execute(
        select(Channel).where(Channel.id == channel_id).with_for_update()
    )
    return result.scalar_one_or_none()


async def _reserve_channel_estimated_balance(db: AsyncSession, channel_id: str, amount: float) -> None:
    if amount <= 0:
        return
    channel = await _load_channel_for_update(db, channel_id)
    if not channel:
        return
    refresh_channel_balance(channel)
    current = float(channel.estimated_balance or 0.0)
    channel.estimated_balance = round(current - amount, 6)
    channel.estimated_balance_updated_at = now_shanghai()
    refresh_channel_balance(channel)


async def _release_channel_estimated_balance(db: AsyncSession, channel_id: str, amount: float) -> None:
    if amount <= 0:
        return
    channel = await _load_channel_for_update(db, channel_id)
    if not channel:
        return
    refresh_channel_balance(channel)
    current = float(channel.estimated_balance or 0.0)
    channel.estimated_balance = round(current + amount, 6)
    channel.estimated_balance_updated_at = now_shanghai()
    refresh_channel_balance(channel)


async def create_channel_cost_log(
    db: AsyncSession,
    *,
    api_key,
    channel_model,
    request_id: str | None,
    request_type: str,
    cost_amount: float,
    billing_unit: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
    billed_requests: int = 0,
    billed_seconds: int = 0,
    status: str = "confirmed",
    source: str = "runtime",
    task_id: str | None = None,
    error_message: str | None = None,
) -> ChannelCostLog | None:
    if cost_amount <= 0:
        return None

    log = ChannelCostLog(
        id=str(uuid.uuid4()),
        channel_id=channel_model.channel_id,
        provider_id=getattr(channel_model, "id", None),
        published_model_id=getattr(channel_model, "published_model_id", None),
        request_id=request_id,
        task_id=task_id,
        api_key_id=api_key.id,
        user_id=api_key.user_id,
        org_id=api_key.org_id,
        upstream_model=channel_model.upstream_model,
        request_type=request_type,
        billing_unit=billing_unit,
        cost_amount=cost_amount,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cache_creation_tokens=cache_creation_tokens,
        cache_read_tokens=cache_read_tokens,
        billed_requests=billed_requests,
        billed_seconds=billed_seconds,
        status=status,
        source=source,
        error_message=error_message,
        confirmed_at=now_shanghai() if status == "confirmed" else None,
    )
    db.add(log)

    if status in {"estimated", "confirmed"}:
        await _reserve_channel_estimated_balance(db, channel_model.channel_id, cost_amount)

    await db.flush()
    return log


async def confirm_channel_cost_log(
    db: AsyncSession,
    log_id: str,
    actual_cost: float | None = None,
) -> ChannelCostLog | None:
    result = await db.execute(
        select(ChannelCostLog).where(ChannelCostLog.id == log_id).with_for_update()
    )
    log = result.scalar_one_or_none()
    if not log:
        return None

    if log.status == "confirmed":
        return log

    reserved = float(log.cost_amount or 0.0)
    actual = float(actual_cost if actual_cost is not None else reserved)

    if log.status == "estimated":
        diff = actual - reserved
        if diff > 0:
            await _reserve_channel_estimated_balance(db, log.channel_id, diff)
        elif diff < 0:
            await _release_channel_estimated_balance(db, log.channel_id, abs(diff))

    log.cost_amount = actual
    log.status = "confirmed"
    log.confirmed_at = now_shanghai()
    await db.flush()
    return log


async def reverse_channel_cost_log(
    db: AsyncSession,
    log_id: str,
    error_message: str | None = None,
) -> ChannelCostLog | None:
    result = await db.execute(
        select(ChannelCostLog).where(ChannelCostLog.id == log_id).with_for_update()
    )
    log = result.scalar_one_or_none()
    if not log:
        return None

    if log.status == "reversed":
        return log

    if log.status in {"estimated", "confirmed"}:
        await _release_channel_estimated_balance(db, log.channel_id, float(log.cost_amount or 0.0))

    log.status = "reversed"
    log.error_message = error_message or log.error_message
    log.confirmed_at = now_shanghai()
    await db.flush()
    return log
