import time
import json
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.model_availability import (
    has_non_empty_completion_output,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
    mark_model_runtime_unavailable,
)
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption
from app.core.request_id import get_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.user_errors import concise_model_error, is_request_payload_error, model_recheck_guidance, pick_primary_failure_reason
from app.core.model_provider_utils import apply_sku_fixed_parameters
from app.models.api_key import ApiKey
from app.providers import get_provider

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10
MAX_INTERACTIVE_REQUEST_SECONDS = 45


def _estimated_completion_output_tokens(body: dict) -> int:
    value = body.get("max_tokens")
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return 4096


@router.post("/completions")
async def create_completion(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    model_name = body.get("model")
    is_stream = body.get("stream", False)
    request_id = get_request_id(request)

    if not model_name:
        raise HTTPException(status_code=400, detail="缺少 model 参数")

    if not body.get("prompt"):
        raise HTTPException(status_code=400, detail="缺少 prompt 参数")

    # 模型白名单检查
    if api_key.allowed_models:
        models_list = api_key.allowed_models
        if isinstance(models_list, dict):
            models_list = models_list.get("models", [])
        if model_name not in models_list:
            raise HTTPException(status_code=403, detail=f"此API Key无权使用模型: {model_name}")

    # 组织模型可见性检查
    await ensure_model_visible(api_key, model_name)


    # 限流检查
    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit)
    if not allowed:
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后重试")

    if api_key.org_id:
        org_allowed = await check_rate_limit(f"org:{api_key.org_id}", api_key.organization.rate_limit)
        if not org_allowed:
            raise HTTPException(status_code=429, detail="组织请求频率超限")

    # 带容灾的渠道选择与调用
    excluded_channels: list[str] = []
    last_error = None
    failure_reasons: list[str] = []
    request_deadline = time.time() + MAX_INTERACTIVE_REQUEST_SECONDS
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    user_group = api_key.user.group if api_key.user else ""
    pre_info = None
    pre_amount = 0.0

    for attempt in range(MAX_RETRY):
        remaining_seconds = request_deadline - time.time()
        if remaining_seconds <= 0:
            last_error = f"请求超时（>{MAX_INTERACTIVE_REQUEST_SECONDS}秒）"
            break

        result = await ChannelRouter.select_channel(db, model_name, excluded_channels)
        if not result:
            break

        channel, channel_model = result
        apply_sku_fixed_parameters(body, channel_model)
        group_ratios = None
        _pm = getattr(channel_model, "published_model", None)
        if _pm:
            group_ratios = _pm.group_ratios
        if pre_info is None and charge_mode != "free":
            try:
                pre_info = await pre_consume(
                    api_key,
                    channel_model,
                    estimated_output_tokens=_estimated_completion_output_tokens(body),
                    user_group=user_group,
                    group_ratios=group_ratios,
                    request_id=request_id,
                )
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)
        provider = get_provider(channel, channel_model)
        provider_timeout = max(1.0, min(float(remaining_seconds), 30.0))
        provider.timeout = httpx.Timeout(provider_timeout, connect=min(10.0, provider_timeout))
        start_time = time.time()

        try:
            if is_stream:
                return await _handle_stream(
                    provider, body, db, api_key, channel, channel_model,
                    request_id, start_time, user_group, group_ratios, pre_amount,
                )
            else:
                return await _handle_non_stream(
                    provider, body, db, api_key, channel, channel_model,
                    request_id, start_time, user_group, group_ratios, pre_amount,
                )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e)
            logger.warning(f"Completions channel {channel.name} failed (attempt {attempt + 1}): {public_error}")
            last_error = public_error
            failure_reasons.append(public_error)

            await ChannelRouter.report_failure(db, channel, error=last_error)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "chat",
                0, 0, latency_ms, is_stream,
                status="error", error_message=last_error,
                user_group=user_group,
                group_ratios=group_ratios,
            )
            excluded_channels.append(channel.id)

    primary_error = pick_primary_failure_reason(failure_reasons, last_error)
    if is_request_payload_error(primary_error):
        if pre_amount > 0:
            await refund_consumption(api_key, pre_amount, request_id=request_id)
        raise HTTPException(status_code=400, detail=f"请求无法被上游接受（请求内容问题，非模型故障）：{primary_error}")
    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    await mark_model_all_channels_unavailable(db, model_name, primary_error or "所有渠道均不可用")
    raise HTTPException(status_code=502, detail=model_recheck_guidance(model_name, primary_error))


async def _handle_non_stream(
    provider, body, db, api_key, channel, channel_model,
    request_id, start_time, user_group, group_ratios, pre_amount,
):
    result = await provider.completions(body)
    latency_ms = int((time.time() - start_time) * 1000)

    if not has_non_empty_completion_output(result):
        await mark_model_runtime_unavailable(db, channel_model.model_name, "响应内容为空")
        raise ValueError("模型返回空响应，已自动标记为不可用")

    # 回写模型名
    result["model"] = channel_model.model_name
    await mark_model_runtime_available(db, channel_model.model_name)

    usage = result.get("usage", {})
    prompt_tokens = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)

    await ChannelRouter.report_success(db, channel)
    await sync_record_and_settle(
        api_key, channel_model, request_id, "chat",
        prompt_tokens, completion_tokens, latency_ms, False,
        user_group=user_group,
        group_ratios=group_ratios,
        pre_amount=pre_amount,
    )

    return result


async def _handle_stream(
    provider, body, db, api_key, channel, channel_model,
    request_id, start_time, user_group, group_ratios, pre_amount,
):
    collected_text = []
    prompt_tokens = 0
    completion_tokens = 0

    async def generate():
        nonlocal prompt_tokens, completion_tokens
        try:
            async for chunk_str in provider.completions_stream(body):
                yield chunk_str
                if chunk_str.startswith("data: ") and chunk_str.strip() != "data: [DONE]":
                    try:
                        chunk_data = json.loads(chunk_str[6:])
                        if "usage" in chunk_data:
                            prompt_tokens = chunk_data["usage"].get("prompt_tokens", 0)
                            completion_tokens = chunk_data["usage"].get("completion_tokens", 0)
                        choices = chunk_data.get("choices", [])
                        if choices:
                            text = choices[0].get("text", "")
                            if text:
                                collected_text.append(text)
                    except (json.JSONDecodeError, KeyError, IndexError):
                        pass
        finally:
            latency_ms = int((time.time() - start_time) * 1000)
            if completion_tokens == 0 and collected_text:
                full_text = "".join(collected_text)
                completion_tokens = max(1, len(full_text) // 4)
            if "".join(collected_text).strip():
                await mark_model_runtime_available(db, channel_model.model_name)
                await ChannelRouter.report_success(db, channel)
                await sync_record_and_settle(
                    api_key, channel_model, request_id, "chat",
                    prompt_tokens, completion_tokens, latency_ms, True,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    pre_amount=pre_amount,
                )
            else:
                await mark_model_runtime_unavailable(db, channel_model.model_name, "流式响应内容为空")
                await ChannelRouter.report_failure(db, channel, error="流式响应内容为空")
                await sync_record_and_settle(
                    api_key, channel_model, request_id, "chat",
                    prompt_tokens, completion_tokens, latency_ms, True,
                    status="error",
                    error_message="流式响应内容为空",
                    user_group=user_group,
                    group_ratios=group_ratios,
                )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Request-Id": request_id,
        },
    )
