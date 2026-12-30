"""Background recovery for model-market unavailable cards.

The marketplace marks a published model unavailable when all of its active
bindings point at channels in ``down`` state. This module only tries to recover
those channels; it does not mark new failures down.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import now_shanghai
from app.core.cache import invalidate_channel_cache
from app.core.model_availability import (
    has_non_empty_chat_output,
    has_non_empty_embedding_output,
    has_non_empty_rerank_output,
)
from app.core.model_protocols import normalize_endpoint_type
from app.core.upstream_headers import bearer_auth_headers
from app.models.channel import Channel, ChannelModel
from app.models.published_model import ModelProvider, PublishedModel
from app.providers import get_provider

logger = logging.getLogger(__name__)

LIGHTWEIGHT_ENDPOINTS = {"chat_completions", "embeddings", "rerank"}
MEDIA_ENDPOINTS = {"images_generations", "responses", "audio_speech"}
UNSUPPORTED_AUTO_RECOVERY_ENDPOINTS = {"audio_transcriptions"}

_RECOVERY_BACKOFF_UNTIL: dict[str, float] = {}
_RECOVERY_FAILURES: dict[str, int] = {}


@dataclass
class RecoveryTarget:
    model_id: str
    channel: Channel
    binding: ModelProvider | ChannelModel
    category: str | None
    endpoint_type: str
    exact_probe: bool = False

    @property
    def upstream_model(self) -> str:
        return getattr(self.binding, "upstream_model", "") or getattr(
            self.binding,
            "model_name",
            "",
        )


@dataclass
class ProbeOutcome:
    target: RecoveryTarget
    ok: bool
    error: str | None = None
    latency_ms: int | None = None


def _probe_timeout(channel: Channel, endpoint_type: str, exact_probe: bool) -> httpx.Timeout:
    configured = float(getattr(channel, "timeout_seconds", 0) or 30)
    if exact_probe:
        configured = max(configured, 60.0)
    else:
        configured = min(max(configured, 5.0), 30.0)
    if endpoint_type == "images_generations":
        configured = max(configured, 90.0)
    return httpx.Timeout(configured, connect=min(10.0, configured))


def _endpoint_for_binding(binding: ModelProvider | ChannelModel, category: str | None = None) -> str:
    return normalize_endpoint_type(
        getattr(binding, "endpoint_type", None),
        getattr(binding, "upstream_model", "") or getattr(binding, "model_name", ""),
        category,
    )


def _looks_like_chat_model(model_name: str) -> bool:
    name = (model_name or "").lower()
    non_chat_tokens = (
        "embedding",
        "embed",
        "bge-",
        "gte-",
        "rerank",
        "reranker",
        "image",
        "t2i",
        "i2i",
        "video",
        "t2v",
        "i2v",
        "tts",
        "speech",
        "transcribe",
        "whisper",
        "stt",
    )
    return not any(token in name for token in non_chat_tokens)


def _select_channel_probe_model(channel: Channel) -> ChannelModel | None:
    active_models = [model for model in channel.models if model.is_active]
    chat_models = [
        model
        for model in active_models
        if _endpoint_for_binding(model) == "chat_completions"
        and _looks_like_chat_model(model.upstream_model)
    ]
    if not chat_models:
        return None

    preferred_prefixes = (
        "gpt-4o",
        "gpt-3.5",
        "gpt-4",
        "gpt-5",
        "claude-",
        "gemini-",
        "deepseek-",
        "qwen-",
        "grok-",
        "moonshot-",
        "glm-",
    )
    return next(
        (
            model
            for model in chat_models
            if any(model.upstream_model.lower().startswith(p) for p in preferred_prefixes)
        ),
        chat_models[0],
    )


def _model_active_providers(pm: PublishedModel) -> list[ModelProvider]:
    return [
        provider
        for provider in pm.providers
        if provider.is_active and provider.channel and provider.channel.is_active
    ]


def _is_market_unavailable(pm: PublishedModel) -> bool:
    providers = _model_active_providers(pm)
    return bool(providers) and not any(provider.channel.status != "down" for provider in providers)


def _backoff_active(key: str) -> bool:
    return time.time() < _RECOVERY_BACKOFF_UNTIL.get(key, 0.0)


def _record_probe_success(key: str) -> None:
    _RECOVERY_BACKOFF_UNTIL.pop(key, None)
    _RECOVERY_FAILURES.pop(key, None)


def _record_probe_failure(key: str) -> int:
    failures = min(_RECOVERY_FAILURES.get(key, 0) + 1, 5)
    _RECOVERY_FAILURES[key] = failures
    delay = min(180 * (2**failures), 1800)
    _RECOVERY_BACKOFF_UNTIL[key] = time.time() + delay
    return delay


def _describe_exception(exc: Exception) -> str:
    if isinstance(exc, httpx.ReadTimeout):
        return "上游响应超时"
    if isinstance(exc, httpx.ConnectTimeout):
        return "连接上游超时"
    if isinstance(exc, httpx.TimeoutException):
        return "请求超时"
    if isinstance(exc, httpx.HTTPStatusError):
        resp = exc.response
        detail = ""
        try:
            payload = resp.json()
            if isinstance(payload, dict):
                error = payload.get("error")
                if isinstance(error, dict):
                    detail = str(error.get("message") or error.get("code") or "").strip()
                elif error:
                    detail = str(error).strip()
                detail = detail or str(payload.get("message") or payload.get("detail") or "").strip()
        except Exception:
            detail = (resp.text or "").strip()

        text = f"HTTP {resp.status_code} {resp.reason_phrase or ''}".strip()
        if detail:
            text = f"{text}: {detail}"
        return text[:200]

    text = str(exc).strip()
    return text[:200] if text else exc.__class__.__name__


def _build_targets(
    models: list[PublishedModel],
    *,
    batch_size: int,
    exact_media_probe: bool,
) -> tuple[list[RecoveryTarget], dict[str, list[PublishedModel]], int, int]:
    unavailable_models = [pm for pm in models if _is_market_unavailable(pm)]
    selected_models = unavailable_models[: max(batch_size, 1)]
    by_channel: dict[str, list[PublishedModel]] = {}
    targets: dict[str, RecoveryTarget] = {}
    skipped = 0

    for pm in selected_models:
        for provider in _model_active_providers(pm):
            channel = provider.channel
            by_channel.setdefault(channel.id, []).append(pm)
            if _backoff_active(channel.id):
                skipped += 1
                continue

            channel_probe = _select_channel_probe_model(channel)
            if channel_probe:
                targets.setdefault(
                    channel.id,
                    RecoveryTarget(
                        model_id=pm.model_id,
                        channel=channel,
                        binding=channel_probe,
                        category="chat",
                        endpoint_type="chat_completions",
                    ),
                )
                continue

            endpoint = _endpoint_for_binding(provider, pm.category)
            if endpoint in UNSUPPORTED_AUTO_RECOVERY_ENDPOINTS:
                skipped += 1
                continue
            if endpoint not in LIGHTWEIGHT_ENDPOINTS and not (
                exact_media_probe and endpoint in MEDIA_ENDPOINTS
            ):
                skipped += 1
                continue

            targets.setdefault(
                channel.id,
                RecoveryTarget(
                    model_id=pm.model_id,
                    channel=channel,
                    binding=provider,
                    category=pm.category,
                    endpoint_type=endpoint,
                    exact_probe=endpoint not in LIGHTWEIGHT_ENDPOINTS,
                ),
            )

    return list(targets.values()), by_channel, len(unavailable_models), skipped


async def _probe_lightweight_target(target: RecoveryTarget) -> None:
    provider = get_provider(target.channel, target.binding)
    provider.timeout = _probe_timeout(
        target.channel,
        target.endpoint_type,
        target.exact_probe,
    )

    if target.endpoint_type == "chat_completions":
        result = await provider.chat_completions(
            {
                "model": target.upstream_model,
                "messages": [{"role": "user", "content": "hi"}],
                # 思考模型 5 个 token 会被思考耗尽导致探活永远失败，
                # down 渠道永远无法自动恢复；512 足够简单问候输出正文。
                "max_tokens": 512,
            }
        )
        if not has_non_empty_chat_output(result):
            raise ValueError("响应内容为空")
        return

    if target.endpoint_type == "embeddings":
        result = await provider.embeddings({"model": target.upstream_model, "input": "hello"})
        if not has_non_empty_embedding_output(result):
            raise ValueError("向量结果为空")
        return

    if target.endpoint_type == "rerank":
        async with httpx.AsyncClient(
            timeout=_probe_timeout(target.channel, target.endpoint_type, False)
        ) as client:
            resp = await client.post(
                f"{target.channel.base_url.rstrip('/')}/rerank",
                headers=bearer_auth_headers(target.channel.api_key),
                json={
                    "model": target.upstream_model,
                    "query": "hello",
                    "documents": ["hi", "world"],
                },
            )
            resp.raise_for_status()
            if not has_non_empty_rerank_output(resp.json()):
                raise ValueError("重排序结果为空")
        return

    raise ValueError(f"不支持的轻量探活端点: {target.endpoint_type}")


async def _probe_exact_media_target(target: RecoveryTarget) -> None:
    from app.api.admin.published_models import _run_channel_model_probe

    async with httpx.AsyncClient(
        timeout=_probe_timeout(target.channel, target.endpoint_type, True)
    ) as client:
        await _run_channel_model_probe(
            client,
            target.channel,
            target.upstream_model,
            target.category or "",
            target.endpoint_type,
            getattr(target.binding, "test_payload", None),
            getattr(target.binding, "protocol_profile_resolved", None),
        )


async def _probe_target(target: RecoveryTarget) -> ProbeOutcome:
    start = time.time()
    try:
        if target.exact_probe:
            await _probe_exact_media_target(target)
        else:
            await _probe_lightweight_target(target)
        return ProbeOutcome(
            target=target,
            ok=True,
            latency_ms=int((time.time() - start) * 1000),
        )
    except Exception as exc:
        return ProbeOutcome(
            target=target,
            ok=False,
            error=_describe_exception(exc),
            latency_ms=int((time.time() - start) * 1000),
        )


def _set_channel_recovered(channel: Channel) -> bool:
    changed = (
        channel.status != "active"
        or channel.consecutive_failures != 0
        or channel.auto_disabled_at is not None
    )
    channel.status = "active"
    channel.consecutive_failures = 0
    channel.auto_disabled_at = None
    channel.last_health_check = now_shanghai()
    return changed


def _find_channel_model(channel: Channel, upstream_model: str) -> ChannelModel | None:
    return next((model for model in channel.models if model.upstream_model == upstream_model), None)


def _mark_probe_success(target: RecoveryTarget, affected_models: list[PublishedModel]) -> None:
    now = now_shanghai()
    channel_model = (
        target.binding
        if isinstance(target.binding, ChannelModel)
        else _find_channel_model(target.channel, target.upstream_model)
    )
    if channel_model:
        channel_model.test_status = "ok"
        channel_model.test_error = None
        channel_model.tested_at = now

    for pm in affected_models:
        pm.test_status = "ok"
        pm.test_error = None
        pm.tested_at = now


def _mark_probe_failure(
    target: RecoveryTarget,
    affected_models: list[PublishedModel],
    error: str | None,
) -> None:
    now = now_shanghai()
    message = error or "自动恢复探活失败"
    if isinstance(target.binding, ChannelModel):
        target.binding.test_error = message
        target.binding.tested_at = now
    else:
        channel_model = _find_channel_model(target.channel, target.upstream_model)
        if channel_model:
            channel_model.test_error = message
            channel_model.tested_at = now

    for pm in affected_models:
        if pm.test_status != "ok":
            pm.test_error = message
            pm.tested_at = now


async def recover_unavailable_market_models(
    db: AsyncSession,
    *,
    batch_size: int = 20,
    concurrency: int = 3,
    exact_media_probe: bool = False,
) -> dict[str, Any]:
    """Try to recover channels behind currently unavailable marketplace models."""
    result = await db.execute(
        select(PublishedModel)
        .where(PublishedModel.is_published == True)
        .options(
            selectinload(PublishedModel.providers)
            .selectinload(ModelProvider.channel)
            .selectinload(Channel.models)
        )
        .order_by(PublishedModel.model_id)
    )
    models = result.scalars().all()

    targets, models_by_channel, unavailable_total, skipped = _build_targets(
        models,
        batch_size=batch_size,
        exact_media_probe=exact_media_probe,
    )
    if not targets:
        return {
            "unavailable": unavailable_total,
            "checked": 0,
            "recovered": 0,
            "failed": 0,
            "skipped": skipped,
            "results": [],
        }

    sem = asyncio.Semaphore(max(concurrency, 1))

    async def run_one(target: RecoveryTarget) -> ProbeOutcome:
        async with sem:
            return await _probe_target(target)

    outcomes = await asyncio.gather(*(run_one(target) for target in targets))
    recovered = 0
    failed = 0
    changed = False
    response_items = []

    for outcome in outcomes:
        target = outcome.target
        affected_models = models_by_channel.get(target.channel.id, [])
        if outcome.ok:
            if _set_channel_recovered(target.channel):
                changed = True
            _mark_probe_success(target, affected_models)
            _record_probe_success(target.channel.id)
            recovered += 1
        else:
            failed += 1
            delay = _record_probe_failure(target.channel.id)
            _mark_probe_failure(target, affected_models, outcome.error)
            logger.info(
                "Model auto recovery probe failed: channel=%s model=%s error=%s next_retry=%ss",
                target.channel.name,
                target.model_id,
                outcome.error,
                delay,
            )

        response_items.append(
            {
                "channel_id": target.channel.id,
                "channel_name": target.channel.name,
                "model": target.model_id,
                "upstream_model": target.upstream_model,
                "endpoint_type": target.endpoint_type,
                "status": "ok" if outcome.ok else "failed",
                "latency_ms": outcome.latency_ms,
                "error": outcome.error,
            }
        )

    if changed:
        invalidate_channel_cache()

    return {
        "unavailable": unavailable_total,
        "checked": len(outcomes),
        "recovered": recovered,
        "failed": failed,
        "skipped": skipped,
        "results": response_items,
    }
