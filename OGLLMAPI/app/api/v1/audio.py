import time
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption
from app.core.model_availability import (
    has_non_empty_transcription_output,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
    mark_model_runtime_unavailable,
)
from app.core.request_id import normalize_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.user_errors import concise_model_error, model_recheck_guidance
from app.models.api_key import ApiKey
from app.providers import get_provider

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10


def _estimate_audio_duration_seconds(file_content: bytes) -> int:
    return max(1, int(len(file_content) / 16000))


@router.post("/audio/transcriptions")
async def create_transcription(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    model: str = Form("whisper-1"),
    language: str = Form(None),
    prompt: str = Form(None),
    response_format: str = Form("json"),
    temperature: float = Form(0),
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    model_name = model
    request_id = normalize_request_id(getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id"))
    response.headers["X-Request-Id"] = request_id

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

    # 读取文件内容
    file_content = await file.read()
    file_name = file.filename or "audio.wav"

    # 构建请求参数
    form_data = {
        "model": model_name,
        "response_format": response_format,
        "temperature": temperature,
    }
    if language:
        form_data["language"] = language
    if prompt:
        form_data["prompt"] = prompt

    # 带容灾的渠道选择与调用
    excluded_channels: list[str] = []
    last_error = None
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    pre_info = None
    pre_amount = 0.0
    estimated_seconds = _estimate_audio_duration_seconds(file_content)
    estimated_prompt_tokens = estimated_seconds * 100

    for attempt in range(MAX_RETRY):
        result = await ChannelRouter.select_channel(db, model_name, excluded_channels)
        if not result:
            break

        channel, channel_model = result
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
                if getattr(channel_model, "pricing_mode", "token") == "second":
                    pre_kwargs["estimated_seconds"] = estimated_seconds
                else:
                    pre_kwargs["estimated_prompt_tokens"] = estimated_prompt_tokens
                    pre_kwargs["estimated_output_tokens"] = 0
                pre_info = await pre_consume(**pre_kwargs)
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)
        provider = get_provider(channel, channel_model)
        start_time = time.time()

        try:
            resp = await provider.audio_transcription(form_data, file_content, file_name)
            latency_ms = int((time.time() - start_time) * 1000)
            if not has_non_empty_transcription_output(resp):
                await mark_model_runtime_unavailable(db, channel_model.model_name, "转写结果为空")
                raise ValueError("转写结果为空")

            # 按音频时长计费: 用 prompt_tokens 存储 seconds * 100
            # 如果上游返回了 duration，使用它；否则按文件大小粗略估算
            duration = resp.get("duration", 0)
            if not duration:
                # 粗略估算：假设音频约 16KB/s
                duration = max(1, len(file_content) / 16000)
            prompt_tokens = int(duration * 100)

            await mark_model_runtime_available(db, channel_model.model_name)
            await ChannelRouter.report_success(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "audio",
                prompt_tokens, 0, latency_ms, False,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
            return resp

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e, "音频转写失败")
            logger.warning(f"Audio transcription channel {channel.name} failed (attempt {attempt + 1}): {public_error}")
            last_error = public_error

            await ChannelRouter.report_failure(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "audio",
                0, 0, latency_ms, False, status="error", error_message=last_error,
                user_group=user_group,
                group_ratios=group_ratios,
            )
            excluded_channels.append(channel.id)

    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    await mark_model_all_channels_unavailable(db, model_name, last_error or "音频转写失败")
    raise HTTPException(status_code=502, detail=model_recheck_guidance(model_name, last_error))


@router.post("/audio/speech")
async def create_speech(
    request: Request,
    response: Response,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    model_name = body.get("model", "tts-1")
    request_id = normalize_request_id(getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id"))
    response.headers["X-Request-Id"] = request_id

    if not body.get("input"):
        raise HTTPException(status_code=400, detail="缺少 input 参数")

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
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    pre_info = None
    pre_amount = 0.0
    input_text = body.get("input", "")
    estimated_prompt_tokens = len(input_text)

    for attempt in range(MAX_RETRY):
        result = await ChannelRouter.select_channel(db, model_name, excluded_channels)
        if not result:
            break

        channel, channel_model = result
        group_ratios = None
        _pm = getattr(channel_model, "published_model", None)
        if _pm:
            group_ratios = _pm.group_ratios
        if pre_info is None and charge_mode != "free":
            try:
                pre_info = await pre_consume(
                    api_key,
                    channel_model,
                    estimated_prompt_tokens=estimated_prompt_tokens,
                    estimated_output_tokens=0,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    request_id=request_id,
                )
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)
        provider = get_provider(channel, channel_model)
        start_time = time.time()

        try:
            # 按输入字符数计费
            char_count = len(input_text)
            # 用 prompt_tokens 记录字符数
            prompt_tokens = char_count

            audio_iter, content_type = await provider.audio_speech(body)
            latency_ms = int((time.time() - start_time) * 1000)

            await mark_model_runtime_available(db, channel_model.model_name)
            await ChannelRouter.report_success(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "audio",
                prompt_tokens, 0, latency_ms, True,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )

            return StreamingResponse(
                audio_iter,
                media_type=content_type,
                headers={
                    "X-Request-Id": request_id,
                },
            )

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e, "语音合成失败")
            logger.warning(f"Audio speech channel {channel.name} failed (attempt {attempt + 1}): {public_error}")
            last_error = public_error

            await ChannelRouter.report_failure(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "audio",
                0, 0, latency_ms, False, status="error", error_message=last_error,
                user_group=user_group,
                group_ratios=group_ratios,
            )
            excluded_channels.append(channel.id)

    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    await mark_model_all_channels_unavailable(db, model_name, last_error or "语音合成失败")
    raise HTTPException(status_code=502, detail=model_recheck_guidance(model_name, last_error))
