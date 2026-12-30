import time
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, async_session
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.billing import sync_record_and_settle, pre_consume, refund_consumption
from app.core.request_id import get_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.user_errors import concise_model_error, model_recheck_guidance
from app.models.api_key import ApiKey
from app.providers import get_provider

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10


@router.post("/moderations")
async def create_moderation(
    request: Request,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    model_name = body.get("model", "text-moderation-latest")
    request_id = get_request_id(request)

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

    # 释放请求级 DB 会话，后续使用短生命周期会话
    await db.close()

    # 带容灾的渠道选择与调用
    excluded_channels: list[str] = []
    last_error = None

    pre_info = None
    pre_amount = 0.0
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"

    for attempt in range(MAX_RETRY):
        async with async_session() as ch_db:
            result = await ChannelRouter.select_channel(ch_db, model_name, excluded_channels)
        if not result:
            break

        channel, channel_model = result
        provider = get_provider(channel, channel_model)

        if pre_info is None and charge_mode != "free":
            try:
                pre_info = await pre_consume(
                    api_key, channel_model,
                    estimated_output_tokens=4096,
                    request_id=request_id,
                )
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)

        start_time = time.time()

        try:
            resp = await provider.moderations(body)
            latency_ms = int((time.time() - start_time) * 1000)

            async with async_session() as ok_db:
                await ChannelRouter.report_success(ok_db, channel)
                await ok_db.commit()
            await sync_record_and_settle(
                api_key, channel_model, request_id, "moderation",
                0, 0, latency_ms, False,
                pre_amount=pre_amount,
            )
            return resp

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e, "内容审核失败")
            logger.warning(f"Moderation channel {channel.name} failed (attempt {attempt + 1}): {public_error}")
            last_error = public_error

            async with async_session() as fail_db:
                await ChannelRouter.report_failure(fail_db, channel)
                await fail_db.commit()
            await sync_record_and_settle(
                api_key, channel_model, request_id, "moderation",
                0, 0, latency_ms, False,
                status="error", error_message=last_error,
            )
            excluded_channels.append(channel.id)

    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)
    raise HTTPException(status_code=502, detail=model_recheck_guidance(model_name, last_error))
