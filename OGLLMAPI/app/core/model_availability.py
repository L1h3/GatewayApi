import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.core.cache import invalidate_channel_cache
from app.database import async_session
from app.models.channel import ChannelModel
from app.models.published_model import PublishedModel

_logger = logging.getLogger(__name__)


def message_has_reasoning_output(message: dict | None) -> bool:
    """思考模型（GLM/deepseek/kimi 等）在 max_tokens 被思考耗尽时，上游返回
    HTTP 200、正文为空、只有 reasoning_content（或 Anthropic thinking 块）。
    这是上游的正常响应，说明渠道本身可用，绝不能据此把渠道标记为故障。"""
    if not isinstance(message, dict):
        return False

    reasoning = message.get("reasoning_content")
    if isinstance(reasoning, str) and reasoning.strip():
        return True

    content = message.get("content")
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "thinking":
                if str(item.get("thinking") or "").strip():
                    return True
    return False


def has_non_empty_chat_output(response: dict | None) -> bool:
    if not isinstance(response, dict):
        return False

    choices = response.get("choices") or []
    if not choices:
        return False

    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return True
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    return True

    if message.get("tool_calls") or message.get("function_call"):
        return True
    if choices[0].get("finish_reason") == "tool_calls":
        return True
    if message_has_reasoning_output(message):
        return True

    return False


def has_non_empty_completion_output(response: dict | None) -> bool:
    if not isinstance(response, dict):
        return False

    choices = response.get("choices") or []
    if not choices:
        return False

    text = choices[0].get("text")
    return isinstance(text, str) and bool(text.strip())


def has_non_empty_embedding_output(response: dict | None) -> bool:
    if not isinstance(response, dict):
        return False
    data = response.get("data")
    return isinstance(data, list) and len(data) > 0


def has_non_empty_image_output(response: dict | None) -> bool:
    if not isinstance(response, dict):
        return False
    data = response.get("data")
    if isinstance(data, list) and len(data) > 0:
        return True
    output = response.get("output")
    return isinstance(output, list) and len(output) > 0


def has_non_empty_transcription_output(response: dict | None) -> bool:
    if not isinstance(response, dict):
        return False
    text = response.get("text")
    if isinstance(text, str) and text.strip():
        return True
    segments = response.get("segments")
    return isinstance(segments, list) and len(segments) > 0


def has_non_empty_rerank_output(response: dict | None) -> bool:
    if not isinstance(response, dict):
        return False
    for key in ("results", "data"):
        value = response.get(key)
        if isinstance(value, list) and len(value) > 0:
            return True
    return False


async def mark_model_runtime_unavailable(
    db: AsyncSession,
    model_id: str,
    reason: str,
) -> None:
    # Runtime failures are often transient: a slow response, upstream rate limit, or one
    # concurrent request timing out. Persisting them into test_status makes a working
    # single-channel model disappear from routing after one bad call. Manual/admin probes
    # own test_status; runtime health is handled by channel consecutive_failures/status.
    return


async def mark_model_all_channels_unavailable(
    db: AsyncSession,
    model_id: str,
    reason: str,
) -> None:
    """持久标记公开模型在本次路由中已无可用渠道。

    单次上游失败仍交给渠道熔断和手动检测处理；只有路由已经确认没有任何
    可用渠道时，才给管理员留下模型级不可用标记。
    """
    reason_text = str(reason or "所有渠道均不可用").strip()[:1000]
    try:
        async with async_session() as session:
            result = await session.execute(
                select(PublishedModel).where(PublishedModel.model_id == model_id)
            )
            pm = result.scalars().first()
            if not pm:
                return

            changed = pm.test_status != "failed" or pm.test_error != reason_text
            if changed:
                pm.test_status = "failed"
                pm.test_error = reason_text
                pm.tested_at = now_shanghai()
                await session.commit()
                invalidate_channel_cache()
    except Exception as e:
        _logger.warning("mark_model_all_channels_unavailable failed (model=%s): %s", model_id, e)

    from app.core.alerts import send_model_all_down_alert
    asyncio.create_task(send_model_all_down_alert(model_id, reason_text))


async def mark_model_runtime_available(
    db: AsyncSession,
    model_id: str,
) -> None:
    # 与 mark_channel_model_runtime_available 同理：记账失败不得影响正在服务的响应。
    try:
        async with async_session() as session:
            result = await session.execute(
                select(PublishedModel).where(PublishedModel.model_id == model_id)
            )
            pm = result.scalars().first()
            if not pm:
                return

            changed = pm.test_status != "ok" or bool(pm.test_error)
            if not changed:
                return

            pm.test_status = "ok"
            pm.test_error = None
            pm.tested_at = now_shanghai()
            await session.commit()
            invalidate_channel_cache()
    except Exception as e:
        _logger.warning("mark_model_runtime_available failed (model=%s): %s", model_id, e)


async def mark_channel_model_runtime_unavailable(
    db: AsyncSession,
    channel_model,
    reason: str,
) -> None:
    # See mark_model_runtime_unavailable: do not turn a transient runtime failure into
    # a persistent probe failure that blocks future routing.
    return


async def mark_channel_model_runtime_available(
    db: AsyncSession,
    channel_model,
) -> None:
    # 这段记账运行在流式响应生成器内部：它抛出的任何异常都会炸断已经在向
    # 客户端输出的流。channel_models 允许同一 upstream_model 派生多个 SKU
    # 规格，因此这里绝不能假设 (channel_id, upstream_model) 唯一。
    channel_id = getattr(channel_model, "channel_id", "") or ""
    upstream_model = getattr(channel_model, "upstream_model", "") or ""
    if not channel_id or not upstream_model:
        return

    try:
        async with async_session() as session:
            result = await session.execute(
                select(ChannelModel)
                .where(
                    ChannelModel.channel_id == channel_id,
                    ChannelModel.upstream_model == upstream_model,
                )
                .order_by(ChannelModel.tested_at.desc().nulls_last(), ChannelModel.id)
                .limit(1)
            )
            cm = result.scalars().first()
            if not cm:
                return
            cm.test_status = "ok"
            cm.test_error = None
            cm.tested_at = now_shanghai()
            await session.commit()
            invalidate_channel_cache()
    except Exception as e:
        _logger.warning(
            "mark_channel_model_runtime_available failed (channel=%s upstream=%s): %s",
            channel_id, upstream_model, e,
        )
