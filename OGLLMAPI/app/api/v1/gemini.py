"""Google Gemini 原生格式兼容

接收 Gemini generateContent / streamGenerateContent 格式请求，
内部转为 OpenAI 格式走统一路由，响应转回 Gemini 格式返回。
支持流式和非流式。
"""

import json
import time
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, async_session
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption
from app.core.model_availability import mark_model_all_channels_unavailable
from app.core.request_id import get_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.user_errors import concise_model_error, is_request_payload_error, model_recheck_guidance, pick_primary_failure_reason
from app.core.model_provider_utils import apply_sku_fixed_parameters
from app.models.api_key import ApiKey
from app.providers import get_provider
from app.api.v1.chat import _iter_buffered_stream, _prepare_chat_stream

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10


# ── 格式转换：Gemini → OpenAI ──

def _gemini_to_openai(body: dict, model_name: str) -> dict:
    """将 Gemini generateContent 请求转为 OpenAI chat/completions 格式"""
    messages = []

    # systemInstruction → system message
    sys_inst = body.get("systemInstruction")
    if sys_inst:
        parts = sys_inst.get("parts", [])
        text = " ".join(p.get("text", "") for p in parts if p.get("text"))
        if text:
            messages.append({"role": "system", "content": text})

    # contents → messages
    for content in body.get("contents", []):
        role = content.get("role", "user")
        openai_role = "assistant" if role == "model" else "user"
        parts = content.get("parts", [])

        # 处理多模态内容
        openai_content = []
        for part in parts:
            if "text" in part:
                openai_content.append({"type": "text", "text": part["text"]})
            elif "inlineData" in part:
                inline = part["inlineData"]
                mime = inline.get("mimeType", "image/png")
                data = inline.get("data", "")
                openai_content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime};base64,{data}"},
                })

        # 如果只有纯文本，简化为字符串
        if len(openai_content) == 1 and openai_content[0].get("type") == "text":
            messages.append({"role": openai_role, "content": openai_content[0]["text"]})
        elif openai_content:
            messages.append({"role": openai_role, "content": openai_content})

    result = {
        "model": model_name,
        "messages": messages,
        "stream": False,
    }

    # generationConfig → OpenAI 参数
    gen_config = body.get("generationConfig", {})
    if gen_config.get("maxOutputTokens"):
        result["max_tokens"] = gen_config["maxOutputTokens"]
    if gen_config.get("temperature") is not None:
        result["temperature"] = gen_config["temperature"]
    if gen_config.get("topP") is not None:
        result["top_p"] = gen_config["topP"]
    if gen_config.get("stopSequences"):
        result["stop"] = gen_config["stopSequences"]

    return result


def _openai_to_gemini(resp: dict, model_name: str) -> dict:
    """将 OpenAI chat/completions 响应转为 Gemini generateContent 格式"""
    choice = resp.get("choices", [{}])[0]
    message = choice.get("message", {})
    usage = resp.get("usage", {})

    # finish_reason 映射
    fr = choice.get("finish_reason", "")
    reason_map = {"stop": "STOP", "length": "MAX_TOKENS", "content_filter": "SAFETY"}
    finish_reason = reason_map.get(fr, "STOP")

    # 构建 parts
    parts = []
    if message.get("content"):
        parts.append({"text": message["content"]})

    return {
        "candidates": [{
            "content": {"parts": parts, "role": "model"},
            "finishReason": finish_reason,
            "index": 0,
        }],
        "usageMetadata": {
            "promptTokenCount": usage.get("prompt_tokens", 0),
            "candidatesTokenCount": usage.get("completion_tokens", 0),
            "totalTokenCount": usage.get("total_tokens", 0),
        },
        "modelVersion": model_name,
    }


async def _stream_gemini_format(openai_stream, model_name: str):
    """将 OpenAI SSE 流转为 Gemini SSE 流格式"""
    async for chunk_str in openai_stream:
        if isinstance(chunk_str, str):
            for line in chunk_str.strip().split("\n"):
                line = line.strip()
                if not line.startswith("data: "):
                    continue
                data = line[6:]
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                    delta = chunk.get("choices", [{}])[0].get("delta", {})
                    text = delta.get("content", "")

                    finish_reason = chunk.get("choices", [{}])[0].get("finish_reason")
                    gemini_finish = None
                    if finish_reason:
                        fr_map = {"stop": "STOP", "length": "MAX_TOKENS", "content_filter": "SAFETY"}
                        gemini_finish = fr_map.get(finish_reason, "STOP")

                    gemini_chunk = {
                        "candidates": [{
                            "content": {"parts": [{"text": text}], "role": "model"},
                            "index": 0,
                        }],
                    }
                    if gemini_finish:
                        gemini_chunk["candidates"][0]["finishReason"] = gemini_finish

                    # 附带 usage
                    usage = chunk.get("usage")
                    if usage:
                        gemini_chunk["usageMetadata"] = {
                            "promptTokenCount": usage.get("prompt_tokens", 0),
                            "candidatesTokenCount": usage.get("completion_tokens", 0),
                            "totalTokenCount": usage.get("total_tokens", 0),
                        }

                    yield f"data: {json.dumps(gemini_chunk, ensure_ascii=False)}\n\n"
                except (json.JSONDecodeError, IndexError, KeyError):
                    continue


# ── API 端点 ──

async def _handle_gemini_request(
    request: Request,
    model_name: str,
    is_stream: bool,
    api_key: ApiKey,
    db: AsyncSession,
):
    """Gemini 格式请求的统一处理逻辑"""
    body = await request.json()

    if not model_name:
        return JSONResponse(status_code=400, content={"error": {"message": "model is required", "code": 400, "status": "INVALID_ARGUMENT"}})

    # 检查模型白名单
    if api_key.allowed_models:
        allowed = api_key.allowed_models
        if isinstance(allowed, dict):
            allowed = allowed.get("models", [])
        if model_name not in allowed:
            return JSONResponse(status_code=403, content={"error": {"message": f"Model {model_name} not allowed", "code": 403, "status": "PERMISSION_DENIED"}})

    # 组织模型可见性检查
    try:
        await ensure_model_visible(api_key, model_name)
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"error": {"message": exc.detail, "code": exc.status_code, "status": "PERMISSION_DENIED"}})

    # 频率限制
    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit or 20)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"error": {"message": "请求过于频繁，请稍后重试", "code": 429, "status": "RESOURCE_EXHAUSTED"}},
        )

    if api_key.org_id:
        org_allowed = await check_rate_limit(f"org:{api_key.org_id}", api_key.organization.rate_limit)
        if not org_allowed:
            return JSONResponse(
                status_code=429,
                content={"error": {"message": "组织请求频率超限", "code": 429, "status": "RESOURCE_EXHAUSTED"}},
            )

    # 转为 OpenAI 格式
    openai_body = _gemini_to_openai(body, model_name)
    if is_stream:
        openai_body["stream"] = True
    request_id = get_request_id(request)

    user_group = api_key.user.group if api_key.user else ""

    pre_info = None
    pre_amount = 0.0
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"

    await db.close()

    failed_channels = []
    last_error = None
    failure_reasons: list[str] = []
    for attempt in range(MAX_RETRY):
        async with async_session() as ch_db:
            result = await ChannelRouter.select_channel(ch_db, model_name, exclude_channel_ids=failed_channels)
        if not result:
            primary_error = pick_primary_failure_reason(failure_reasons, last_error)
            await mark_model_all_channels_unavailable(db, model_name, primary_error or "无可用渠道")
            message = model_recheck_guidance(model_name, primary_error or "无可用渠道")
            if attempt > 0:
                if pre_amount > 0:
                    await refund_consumption(api_key, pre_amount, request_id=request_id)
                return JSONResponse(status_code=503, content={"error": {"message": message, "code": 503, "status": "UNAVAILABLE"}})
            return JSONResponse(status_code=404, content={"error": {"message": message, "code": 404, "status": "NOT_FOUND"}})

        channel, channel_model = result
        provider = get_provider(channel, channel_model)
        openai_body["model"] = channel_model.upstream_model
        apply_sku_fixed_parameters(openai_body, channel_model)

        # 获取分组倍率（直接从已加载的关联对象读取）
        _pm = getattr(channel_model, "published_model", None)
        group_ratios = _pm.group_ratios if _pm else None

        if pre_info is None and charge_mode != "free":
            try:
                pre_info = await pre_consume(
                    api_key, channel_model,
                    estimated_output_tokens=4096,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    request_id=request_id,
                )
            except Exception:
                async with async_session() as exc_db:
                    await ChannelRouter.report_failure(exc_db, channel)
                    await exc_db.commit()
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)

        start_time = time.time()
        try:
            if is_stream:
                buffered_chunks, stream_iterator = await _prepare_chat_stream(provider, openai_body)
                stream = _iter_buffered_stream(buffered_chunks, stream_iterator)
                return StreamingResponse(
                    _stream_gemini_format(stream, model_name),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Request-Id": request_id},
                )
            else:
                resp = await provider.chat_completions(openai_body)
                latency = int((time.time() - start_time) * 1000)

                usage = resp.get("usage", {})
                prompt_tokens = usage.get("prompt_tokens", 0)
                completion_tokens = usage.get("completion_tokens", 0)
                cache_creation = usage.get("cache_creation_input_tokens", 0)
                cache_read = usage.get("cache_read_input_tokens", 0)

                await sync_record_and_settle(
                    api_key, channel_model, request_id, "generateContent",
                    prompt_tokens, completion_tokens, latency, False,
                    cache_creation_tokens=cache_creation,
                    cache_read_tokens=cache_read,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    pre_amount=pre_amount,
                )

                async with async_session() as ok_db:
                    await ChannelRouter.report_success(ok_db, channel)
                    await ok_db.commit()
                return _openai_to_gemini(resp, model_name)

        except Exception as e:
            public_error = concise_model_error(e, "Gemini 模型调用失败")
            last_error = public_error
            failure_reasons.append(public_error)
            failed_channels.append(channel.id)
            async with async_session() as fail_db:
                await ChannelRouter.report_failure(fail_db, channel, error=public_error)
                await fail_db.commit()
            logger.warning(f"[gemini] Channel {channel.name} failed: {e}")
            if attempt >= MAX_RETRY - 1:
                if pre_amount > 0:
                    await refund_consumption(api_key, pre_amount, request_id=request_id)
                primary_error = pick_primary_failure_reason(failure_reasons, last_error)
                if is_request_payload_error(primary_error):
                    if pre_amount > 0:
                        await refund_consumption(api_key, pre_amount, request_id=request_id)
                    return JSONResponse(status_code=400, content={"error": {"message": f"请求无法被上游接受（请求内容问题，非模型故障）：{primary_error}", "code": 400, "status": "INVALID_ARGUMENT"}})
                await mark_model_all_channels_unavailable(db, model_name, primary_error or "所有渠道均不可用")
                message = model_recheck_guidance(model_name, primary_error)
                return JSONResponse(status_code=502, content={"error": {"message": message, "code": 502, "status": "INTERNAL"}})


@router.post("/models/{model_name}:generateContent")
async def generate_content(
    model_name: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Gemini 原生 generateContent 端点（非流式）"""
    return await _handle_gemini_request(request, model_name, False, api_key, db)


@router.post("/models/{model_name}:streamGenerateContent")
async def stream_generate_content(
    model_name: str,
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Gemini 原生 streamGenerateContent 端点（流式）"""
    return await _handle_gemini_request(request, model_name, True, api_key, db)
