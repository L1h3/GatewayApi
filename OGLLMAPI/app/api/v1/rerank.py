"""POST /v1/rerank — 重排序接口

兼容 Cohere/Jina 格式，透传到上游。
"""

import time
import logging

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption
from app.core.model_availability import (
    has_non_empty_rerank_output,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
    mark_model_runtime_unavailable,
)
from app.core.request_id import normalize_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.user_errors import concise_model_error, model_recheck_guidance
from app.core.upstream_headers import bearer_auth_headers
from app.models.api_key import ApiKey

logger = logging.getLogger(__name__)
router = APIRouter()


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    chinese_chars = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    other_chars = len(text) - chinese_chars
    return max(1, int(chinese_chars * 0.7 + other_chars / 4))


@router.post("/rerank")
async def rerank(
    request: Request,
    response: Response,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    """Rerank 接口 — 透传到上游渠道"""
    body = await request.json()
    model_name = body.get("model", "")
    request_id = normalize_request_id(getattr(request.state, "request_id", None) or request.headers.get("X-Request-Id"))
    response.headers["X-Request-Id"] = request_id

    if not model_name:
        return JSONResponse(status_code=400, content={"error": {"message": "model is required", "type": "invalid_request_error"}})

    # 组织模型可见性检查
    try:
        await ensure_model_visible(api_key, model_name)
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"error": {"message": exc.detail, "type": "invalid_request_error"}})

    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit or 20)
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"error": {"message": "请求过于频繁，请稍后重试", "type": "rate_limit_error"}},
        )

    if api_key.org_id:
        org_allowed = await check_rate_limit(f"org:{api_key.org_id}", api_key.organization.rate_limit)
        if not org_allowed:
            return JSONResponse(
                status_code=429,
                content={"error": {"message": "组织请求频率超限", "type": "rate_limit_error"}},
            )

    result = await ChannelRouter.select_channel(db, model_name)
    if not result:
        await mark_model_all_channels_unavailable(db, model_name, "无可用渠道")
        return JSONResponse(status_code=404, content={"error": {"message": model_recheck_guidance(model_name, "无可用渠道"), "type": "invalid_request_error"}})

    channel, channel_model = result
    body["model"] = channel_model.upstream_model
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    group_ratios = None
    _pm = getattr(channel_model, "published_model", None)
    if _pm:
        group_ratios = _pm.group_ratios
    query = str(body.get("query", "") or "")
    documents = body.get("documents", []) or []
    estimated_prompt_tokens = _estimate_tokens(query) + sum(_estimate_tokens(str(doc or "")) for doc in documents)
    pre_amount = 0.0
    if charge_mode != "free":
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
            pre_amount = (pre_info or {}).get("amount", 0.0)
        except Exception:
            await release_concurrency(channel.id)
            raise

    base_url = channel.base_url.rstrip("/")
    # 尝试 /rerank 和 /v1/rerank
    url = f"{base_url}/rerank" if base_url.endswith("/v1") else f"{base_url}/v1/rerank"

    start = time.time()
    try:
        async with httpx.AsyncClient(timeout=float(channel.timeout_seconds or 60)) as client:
            resp = await client.post(
                url,
                headers=bearer_auth_headers(channel.api_key),
                json=body,
            )
            latency = int((time.time() - start) * 1000)

            if resp.status_code == 200:
                payload = resp.json()
                if not has_non_empty_rerank_output(payload):
                    await mark_model_runtime_unavailable(db, model_name, "重排序结果为空")
                    await ChannelRouter.report_failure(db, channel)
                    await sync_record_and_settle(
                        api_key, channel_model, request_id, "rerank",
                        0, 0, latency, False, status="error", error_message="重排序结果为空",
                        user_group=user_group,
                        group_ratios=group_ratios,
                    )
                    if pre_amount > 0:
                        await refund_consumption(api_key, pre_amount, request_id=request_id)
                    return JSONResponse(
                        status_code=502,
                        content={"error": {"message": "重排序结果为空", "type": "server_error"}},
                    )
                await mark_model_runtime_available(db, model_name)
                await ChannelRouter.report_success(db, channel)
                prompt_tokens = estimated_prompt_tokens
                await sync_record_and_settle(
                    api_key, channel_model, request_id, "rerank",
                    prompt_tokens, 0, latency, False,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    pre_amount=pre_amount,
                )
                return payload
            else:
                public_error = concise_model_error(f"HTTP {resp.status_code}: {resp.text}", "重排序请求失败")
                await mark_model_runtime_unavailable(db, model_name, public_error)
                await ChannelRouter.report_failure(db, channel)
                await sync_record_and_settle(
                    api_key, channel_model, request_id, "rerank",
                    0, 0, latency, False, status="error", error_message=public_error,
                    user_group=user_group,
                    group_ratios=group_ratios,
                )
                if pre_amount > 0:
                    await refund_consumption(api_key, pre_amount, request_id=request_id)
                return JSONResponse(
                    status_code=resp.status_code,
                    content={"error": {"message": public_error, "type": "upstream_error"}},
                )
    except Exception as e:
        public_error = concise_model_error(e, "重排序请求失败")
        await mark_model_runtime_unavailable(db, model_name, public_error)
        await ChannelRouter.report_failure(db, channel)
        await sync_record_and_settle(
            api_key, channel_model, request_id, "rerank",
            0, 0, int((time.time() - start) * 1000), False, status="error", error_message=public_error,
            user_group=user_group,
            group_ratios=group_ratios,
        )
        if pre_amount > 0:
            await refund_consumption(api_key, pre_amount, request_id=request_id)
        return JSONResponse(
            status_code=502,
            content={"error": {"message": public_error, "type": "server_error"}},
        )
