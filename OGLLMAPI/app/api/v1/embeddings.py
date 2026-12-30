import json
import time
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption, is_log_request_body_enabled
from app.core.model_availability import (
    has_non_empty_embedding_output,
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

_MAX_REQUEST_BODY_LEN = 10000


def _safe_json_dumps(obj, max_len: int = _MAX_REQUEST_BODY_LEN) -> str | None:
    try:
        s = json.dumps(obj, ensure_ascii=False)
        if len(s) > max_len:
            return s[:max_len] + "...[truncated]"
        return s
    except Exception:
        return None


def _estimate_text_tokens(text: str) -> int:
    if not text:
        return 0
    chinese_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_chars = len(text) - chinese_chars
    return max(1, int(chinese_chars * 0.7 + other_chars / 4))


def _estimated_embedding_prompt_tokens(value) -> int:
    if isinstance(value, str):
        return _estimate_text_tokens(value)
    if isinstance(value, list):
        total = 0
        for item in value:
            if isinstance(item, str):
                total += _estimate_text_tokens(item)
            elif isinstance(item, list):
                total += len(item)
            else:
                total += _estimate_text_tokens(str(item or ""))
        return total
    return _estimate_text_tokens(str(value or ""))


@router.post("/embeddings")
async def create_embeddings(
    request: Request,
    response: Response,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    model_name = body.get("model")
    # 请求追踪: 优先使用客户端传递的 X-Request-Id
    request_id = normalize_request_id(getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id"))
    response.headers["X-Request-Id"] = request_id

    if not model_name:
        raise HTTPException(status_code=400, detail="缺少 model 参数")

    original_model_name = model_name

    # 模型白名单检查
    if api_key.allowed_models:
        models_list = api_key.allowed_models
        if isinstance(models_list, dict):
            models_list = models_list.get("models", [])
        if model_name not in models_list and original_model_name not in models_list:
            raise HTTPException(status_code=403, detail=f"此API Key无权使用模型: {original_model_name}")

    # 组织模型可见性检查
    await ensure_model_visible(api_key, model_name)


    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit)
    if not allowed:
        raise HTTPException(status_code=429, detail="请求过于频繁")

    # 检查是否需要记录请求体
    log_body = await is_log_request_body_enabled()
    request_body_str = _safe_json_dumps(body) if log_body else None

    excluded: list[str] = []
    last_error = None
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    pre_info = None
    pre_amount = 0.0
    estimated_prompt_tokens = _estimated_embedding_prompt_tokens(body.get("input"))
    for attempt in range(10):
        result = await ChannelRouter.select_channel(db, model_name, excluded)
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
            resp = await provider.embeddings(body)
            latency_ms = int((time.time() - start_time) * 1000)
            if not has_non_empty_embedding_output(resp):
                await mark_model_runtime_unavailable(db, channel_model.model_name, "向量结果为空")
                raise ValueError("向量结果为空")
            usage = resp.get("usage", {})

            response_body_str = _safe_json_dumps(resp) if log_body else None

            await mark_model_runtime_available(db, channel_model.model_name)
            await ChannelRouter.report_success(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "embedding",
                usage.get("prompt_tokens", 0), 0, latency_ms, False,
                request_body=request_body_str,
                response_body=response_body_str,
                user_group=user_group,
                group_ratios=group_ratios,
                pre_amount=pre_amount,
            )
            return resp
        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e, "向量生成失败")
            logger.warning(f"Embedding channel {channel.name} failed: {public_error}")
            last_error = public_error
            await ChannelRouter.report_failure(db, channel)
            await sync_record_and_settle(
                api_key, channel_model, request_id, "embedding",
                0, 0, latency_ms, False, status="error", error_message=last_error,
                request_body=request_body_str,
                user_group=user_group,
                group_ratios=group_ratios,
            )
            excluded.append(channel.id)

    reason = last_error or "embedding 请求失败"
    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    await mark_model_all_channels_unavailable(db, model_name, reason)
    raise HTTPException(status_code=502, detail=model_recheck_guidance(model_name, reason))
