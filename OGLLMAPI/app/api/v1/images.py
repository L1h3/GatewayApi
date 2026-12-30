import time
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption, get_media_generation_limit
from app.core.channel_visibility import attach_actual_channel_name
from app.core.channel_sku import SKUParameterError, normalize_sku_request
from app.core.model_availability import (
    has_non_empty_image_output,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
    mark_model_runtime_unavailable,
)
from app.core.model_protocols import is_async_image_profile
from app.core.public_model_contract import contract_profile_for_model
from app.core.request_id import normalize_request_id
from app.core.rate_limiter import check_rate_limit, check_media_rate_limit
from app.core.user_errors import concise_model_error, model_recheck_guidance
from app.models.api_key import ApiKey
from app.models.published_model import PublishedModel
from app.providers import get_provider

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10


def _uses_minimal_upstream_payload(model_name: str) -> bool:
    return (model_name or "").lower().startswith("gpt-image-2")


def _usage_int(usage: dict, *keys: str) -> int:
    for key in keys:
        value = usage.get(key)
        if value in (None, ""):
            continue
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            continue
    return 0


def _image_request_timeout_seconds(channel) -> float:
    configured = float(getattr(channel, "timeout_seconds", 0) or 0)
    return max(configured, 120.0)


def _is_probable_channel_level_error(message: str) -> bool:
    text = (message or "").lower()
    return any(token in text for token in (
        "http 401",
        "http 403",
        "unauthorized",
        "forbidden",
        "invalid api key",
        "authentication",
        "connecterror",
        "connection refused",
        "name or service not known",
        "temporary failure in name resolution",
        "ssl",
        "tls",
    ))


@router.post("/images/generations")
async def create_image(
    request: Request,
    response: Response,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    model_name = body.get("model", "dall-e-3")
    request_id = normalize_request_id(getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id"))
    response.headers["X-Request-Id"] = request_id

    if not body.get("prompt"):
        raise HTTPException(status_code=400, detail="缺少 prompt 参数")

    pm_result = await db.execute(
        select(PublishedModel)
        .where(PublishedModel.model_id == model_name)
        .options(selectinload(PublishedModel.providers))
    )
    published_model = pm_result.scalar_one_or_none()
    if published_model and is_async_image_profile(contract_profile_for_model(published_model)):
        raise HTTPException(
            status_code=400,
            detail=f"图片模型 {model_name} 是异步图片任务，请调用 /v1/responses 提交，并使用返回的 task_id 查询结果。",
        )

    # 图片生成当前按单张计费。部分本地兼容服务（如 gpt-image-2）只接受最小
    # payload，不能把 n/size 这类 OpenAI 参数强行透传给上游。
    requested_n = 1
    if not _uses_minimal_upstream_payload(model_name):
        body["n"] = 1
    else:
        body.pop("n", None)
        body.pop("size", None)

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

    media_limit = await get_media_generation_limit()
    media_allowed, scope_label = await check_media_rate_limit(api_key, media_limit)
    if not media_allowed:
        raise HTTPException(
            status_code=429,
            detail=f"{scope_label or '当前用户'}图片/视频生成并发限制已达上限，每分钟最多 {media_limit} 次",
        )

    # 带容灾的渠道选择与调用
    excluded_channels: list[str] = []
    last_error = None
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    pre_info = None
    pre_amount = 0.0

    for attempt in range(MAX_RETRY):
        result = await ChannelRouter.select_channel(db, model_name, excluded_channels)
        if not result:
            break

        channel, channel_model = result
        try:
            body = normalize_sku_request(body, channel_model)
        except SKUParameterError as exc:
            await release_concurrency(channel.id)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        group_ratios = None
        _pm = getattr(channel_model, "published_model", None)
        if _pm:
            group_ratios = _pm.group_ratios
        if pre_info is None and charge_mode != "free":
            try:
                pre_kwargs = {
                    "api_key": api_key,
                    "channel_model": channel_model,
                    "request_id": request_id,
                    "user_group": user_group,
                    "group_ratios": group_ratios,
                }
                if getattr(channel_model, "pricing_mode", "token") == "request":
                    pre_kwargs["estimated_requests"] = 1
                else:
                    pre_kwargs["estimated_output_tokens"] = 4096
                pre_info = await pre_consume(**pre_kwargs)
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)
        # 图片生成通常比普通文本更慢，避免被激进的渠道超时过早打断。
        channel.timeout_seconds = _image_request_timeout_seconds(channel)
        provider = get_provider(channel, channel_model)
        start_time = time.time()

        try:
            resp = await provider.image_generations(body)
            latency_ms = int((time.time() - start_time) * 1000)
            if not has_non_empty_image_output(resp):
                await mark_model_runtime_unavailable(db, channel_model.model_name, "图片结果为空")
                raise ValueError("图片结果为空")
            usage = resp.get("usage") if isinstance(resp, dict) else {}
            usage = usage if isinstance(usage, dict) else {}
            n = requested_n

            # 图片模型存在两类计费:
            # 1. 按 token: 优先读取上游 usage，避免使用伪造 token 导致账单失真
            # 2. 按次: 按 n 张图计费
            prompt_tokens = _usage_int(usage, "prompt_tokens", "input_tokens", "text_tokens")
            completion_tokens = _usage_int(usage, "completion_tokens", "output_tokens", "image_tokens")
            total_tokens = _usage_int(usage, "total_tokens")
            if total_tokens > 0 and completion_tokens <= 0 and total_tokens >= prompt_tokens:
                completion_tokens = total_tokens - prompt_tokens

            billed_requests = n if getattr(channel_model, "pricing_mode", "token") == "request" else 0

            if billed_requests == 0 and prompt_tokens == 0 and completion_tokens == 0:
                logger.warning(
                    "Image generation response missing usage for token-priced model: model=%s channel=%s request_id=%s",
                    model_name,
                    channel.name,
                    request_id,
                )

            await mark_model_runtime_available(db, channel_model.model_name)
            await ChannelRouter.report_success(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "image",
                prompt_tokens, completion_tokens, latency_ms, False,
                billed_requests=billed_requests,
                response_body=str(resp)[:10000] if resp is not None else None,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
            return attach_actual_channel_name(resp, api_key=api_key, channel=channel)

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e, "图片生成失败")
            logger.warning(f"Image channel {channel.name} failed (attempt {attempt + 1}): {public_error}")
            last_error = public_error

            # 图像模型失败通常是模型级问题（超时、空图、参数不兼容），不能把聚合渠道
            # 下的所有其它模型一起熔断；只有明确的鉴权/连接类错误才记为渠道级失败。
            if _is_probable_channel_level_error(last_error):
                await ChannelRouter.report_failure(db, channel)
            else:
                await release_concurrency(channel.id)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "image",
                0, 0, latency_ms, False,
                status="error", error_message=last_error,
                user_group=user_group,
                group_ratios=group_ratios,
            )
            # 失败请求最终会抛 HTTPException，提前提交以保留故障审计。
            await db.commit()
            excluded_channels.append(channel.id)

    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    await mark_model_all_channels_unavailable(db, model_name, last_error or "图片生成失败")
    raise HTTPException(status_code=502, detail=model_recheck_guidance(model_name, last_error))
