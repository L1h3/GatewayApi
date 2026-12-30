import json
import time
import asyncio
import logging
import copy

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, async_session
from app.core.auth import authenticate_api_key
from app.core.model_access import ensure_model_visible
from app.core.router import ChannelRouter, release_concurrency
from app.core.model_availability import (
    has_non_empty_chat_output,
    mark_channel_model_runtime_available,
    mark_channel_model_runtime_unavailable,
    mark_model_all_channels_unavailable,
    mark_model_runtime_available,
    mark_model_runtime_unavailable,
)
from app.core.billing import (
    record_usage,
    is_log_request_body_enabled,
    pre_consume,
    refund_consumption,
    is_billable_usage_status,
)
from app.core.request_id import normalize_request_id
from app.core.rate_limiter import check_rate_limit
from app.core.metrics import llm_ttft_seconds
from app.core.token_usage import normalize_token_usage
from app.core.user_errors import concise_model_error, is_request_payload_error, model_recheck_guidance, pick_primary_failure_reason
from app.core.model_provider_utils import apply_sku_fixed_parameters
from app.models.api_key import ApiKey
from app.providers import get_provider

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_RETRY = 10  # 支持更多备选渠道的故障切换
MAX_INTERACTIVE_REQUEST_SECONDS = 120
MIN_CHAT_UPSTREAM_TIMEOUT_SECONDS = 120.0
_background_tasks: set[asyncio.Task] = set()
STREAM_PRIME_MAX_CHUNKS = 64
OPTIONAL_CHAT_PARAMS_RETRY_ON_REJECT = (
    "temperature",
    "top_p",
    "presence_penalty",
    "frequency_penalty",
)

# 请求体最大记录长度
_MAX_REQUEST_BODY_LEN = 10000


def _safe_json_dumps(obj, max_len: int = _MAX_REQUEST_BODY_LEN) -> str:
    """安全序列化 JSON，截断过长内容"""
    try:
        s = json.dumps(obj, ensure_ascii=False)
        if len(s) > max_len:
            return s[:max_len] + "...[truncated]"
        return s
    except Exception:
        return None


def _estimated_chat_output_tokens(body: dict) -> int:
    for key in ("max_completion_tokens", "max_tokens"):
        value = body.get(key)
        if value in (None, ""):
            continue
        try:
            return max(1, int(value))
        except (TypeError, ValueError):
            continue
    return 4096


def _chat_upstream_timeout_seconds(channel) -> float:
    configured = float(getattr(channel, "timeout_seconds", 0) or 0)
    if configured <= 0:
        configured = MIN_CHAT_UPSTREAM_TIMEOUT_SECONDS
    return max(configured, MIN_CHAT_UPSTREAM_TIMEOUT_SECONDS)


def _http_status_error_text(error: httpx.HTTPStatusError) -> str:
    parts = [str(error)]
    response = error.response
    if response is None:
        return parts[0]
    try:
        parts.append(json.dumps(response.json(), ensure_ascii=False))
    except Exception:
        try:
            parts.append(response.text or "")
        except Exception:
            pass
    return " ".join(part for part in parts if part)


def _optional_chat_param_to_drop_for_retry(error: Exception, body: dict) -> str | None:
    """Return an optional sampling parameter that the upstream rejected as unsupported."""
    if not isinstance(error, httpx.HTTPStatusError):
        return None
    if not error.response or error.response.status_code not in {400, 422}:
        return None

    text = _http_status_error_text(error).lower()
    if not any(
        marker in text
        for marker in (
            "deprecated",
            "unsupported",
            "not supported",
            "not support",
            "unrecognized",
            "unknown parameter",
            "invalid parameter",
        )
    ):
        return None

    for param in OPTIONAL_CHAT_PARAMS_RETRY_ON_REJECT:
        if param in body and param in text:
            return param
    return None


async def _call_with_optional_chat_param_retry(call, body: dict):
    request_body = copy.deepcopy(body)
    removed_params: list[str] = []
    while True:
        try:
            return await call(request_body), request_body, tuple(removed_params)
        except Exception as exc:
            param = _optional_chat_param_to_drop_for_retry(exc, request_body)
            if not param or param in removed_params:
                raise
            request_body = copy.deepcopy(request_body)
            request_body.pop(param, None)
            removed_params.append(param)
            logger.info(
                "Retrying chat request without unsupported optional parameter: model=%s parameter=%s",
                request_body.get("model"),
                param,
            )


def _chat_delta_text_fragments(delta: dict) -> list[str]:
    fragments: list[str] = []
    content = delta.get("content")
    if isinstance(content, str) and content.strip():
        fragments.append(content)
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    fragments.append(text)
            elif isinstance(item, str) and item.strip():
                fragments.append(item)

    for key in ("reasoning_content", "reasoning"):
        value = delta.get(key)
        if isinstance(value, str) and value.strip():
            fragments.append(value)
    return fragments


def _chat_stream_chunk_has_output(chunk_str: str) -> bool:
    if not chunk_str.startswith("data: ") or chunk_str.strip() == "data: [DONE]":
        return False
    try:
        chunk_data = json.loads(chunk_str[6:])
    except json.JSONDecodeError:
        return False

    choices = chunk_data.get("choices", [])
    if not choices:
        return False

    delta = choices[0].get("delta", {}) or {}
    if _chat_delta_text_fragments(delta):
        return True
    if delta.get("tool_calls") or delta.get("function_call"):
        return True
    if choices[0].get("finish_reason") == "tool_calls":
        return True
    return False


async def _prepare_chat_stream(provider, body: dict) -> tuple[list[str], object]:
    """Open the upstream stream before returning SSE, so failover can happen pre-output."""
    stream = provider.chat_completions_stream(body)
    iterator = stream.__aiter__()
    buffered_chunks: list[str] = []
    saw_output = False

    try:
        while len(buffered_chunks) < STREAM_PRIME_MAX_CHUNKS:
            chunk_str = await iterator.__anext__()
            buffered_chunks.append(chunk_str)
            if _chat_stream_chunk_has_output(chunk_str):
                saw_output = True
                break
            if chunk_str.strip() == "data: [DONE]":
                break
    except StopAsyncIteration:
        pass
    except Exception:
        close = getattr(iterator, "aclose", None)
        if close:
            await close()
        raise

    if not buffered_chunks or (buffered_chunks[-1].strip() == "data: [DONE]" and not saw_output):
        close = getattr(iterator, "aclose", None)
        if close:
            await close()
        raise ValueError("流式响应内容为空")

    return buffered_chunks, iterator


async def _iter_buffered_stream(buffered_chunks: list[str], stream_iterator):
    for chunk_str in buffered_chunks:
        yield chunk_str
    async for chunk_str in stream_iterator:
        yield chunk_str


def _fire_and_forget(coro):
    """启动异步任务，不阻塞当前请求"""
    try:
        loop = asyncio.get_event_loop()
        task = loop.create_task(coro)
        _background_tasks.add(task)
        task.add_done_callback(_task_done_callback)
    except RuntimeError:
        logger.debug("No event loop for fire-and-forget task")


def _task_done_callback(task: asyncio.Task):
    """后台任务完成回调，记录未捕获的异常"""
    _background_tasks.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc:
        logger.error(f"Background task failed: {exc}", exc_info=exc)


async def _async_record_usage(
    api_key, channel_model, request_id, request_type,
    prompt_tokens, completion_tokens, latency_ms, is_stream,
    status="success", error_message=None,
    request_body=None, response_body=None, ttft_ms=None,
    cache_creation_tokens=0, cache_read_tokens=0,
    user_group="", group_ratios=None,
    pre_amount=0.0,
):
    """在独立 DB session 中异步记录用量（不阻塞响应）"""
    log = None
    try:
        async with async_session() as db:
            log = await record_usage(
                db, api_key, channel_model, request_id, request_type,
                prompt_tokens, completion_tokens, latency_ms, is_stream,
                status=status, error_message=error_message,
                request_body=request_body, response_body=response_body,
                ttft_ms=ttft_ms,
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
                user_group=user_group,
                group_ratios=group_ratios,
                apply_balance_charge=pre_amount <= 0,
            )
            await db.commit()

        # 预扣费结算：多退少补
        if pre_amount > 0:
            from app.core.billing import settle_consumption
            actual_charge = log.charge if is_billable_usage_status(status) else 0.0
            for attempt in range(3):
                try:
                    await settle_consumption(api_key, pre_amount, actual_charge, request_id=request_id)
                    break
                except Exception:
                    if attempt >= 2:
                        raise
                    await asyncio.sleep(0.05 * (attempt + 1))
    except Exception as e:
        logger.error(f"Async usage recording failed: {e}")
        if pre_amount > 0 and log is None:
            try:
                await refund_consumption(
                    api_key,
                    pre_amount,
                    request_id=request_id,
                    reason=f"{request_type} 异步用量记录失败，退还预扣费用",
                )
            except Exception as refund_error:
                logger.error(f"Async precharge refund failed after usage recording error: {refund_error}")


async def _async_report_success(channel):
    """异步报告渠道成功"""
    try:
        async with async_session() as db:
            await ChannelRouter.report_success(db, channel)
            await db.commit()
    except Exception as e:
        logger.error(f"Async report_success failed: {e}")


@router.post("/chat/completions")
async def chat_completions(
    request: Request,
    response: Response,
    api_key: ApiKey = Depends(authenticate_api_key),
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    model_name = body.get("model")
    is_stream = body.get("stream", False)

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


    # 限流检查
    allowed = await check_rate_limit(f"key:{api_key.id}", api_key.rate_limit)
    if not allowed:
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后重试")

    if api_key.org_id:
        org_allowed = await check_rate_limit(f"org:{api_key.org_id}", api_key.organization.rate_limit)
        if not org_allowed:
            raise HTTPException(status_code=429, detail="组织请求频率超限")

    # 检查是否需要记录请求体（带缓存，不再每次查 DB）
    log_body = await is_log_request_body_enabled()
    request_body_str = _safe_json_dumps(body) if log_body else None
    user_group = api_key.user.group if api_key.user else ""
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    pre_info = None
    pre_amount = 0.0

    # 带容灾的渠道选择与调用
    excluded_channels: list[str] = []
    last_error = None
    failure_reasons: list[str] = []
    request_deadline = time.time() + MAX_INTERACTIVE_REQUEST_SECONDS

    for attempt in range(MAX_RETRY):
        remaining_seconds = request_deadline - time.time()
        if remaining_seconds <= 0:
            last_error = f"请求超时（>{MAX_INTERACTIVE_REQUEST_SECONDS}秒）"
            break

        result = await ChannelRouter.select_channel(db, model_name, excluded_channels)
        if not result:
            break

        channel, channel_model = result
        # SKU 固定参数须在预扣费估算之前生效：移除 max_tokens 后估算口径随之变化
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
                    estimated_output_tokens=_estimated_chat_output_tokens(body),
                    user_group=user_group,
                    group_ratios=group_ratios,
                    request_id=request_id,
                )
            except Exception:
                await release_concurrency(channel.id)
                raise
        pre_amount = (pre_info or {}).get("amount", 0.0)
        provider = get_provider(channel, channel_model)
        provider_timeout = max(1.0, min(float(remaining_seconds), _chat_upstream_timeout_seconds(channel)))
        provider.timeout = httpx.Timeout(provider_timeout, connect=min(10.0, provider_timeout))
        start_time = time.time()

        released = False
        try:
            if is_stream:
                # 流式请求：并发计数在 generate() 的 finally 中释放
                return await _handle_stream(
                    provider, body, db, api_key, channel, channel_model,
                    request_id, start_time, log_body, request_body_str,
                    user_group, group_ratios, pre_amount,
                )
            else:
                try:
                    return await _handle_non_stream(
                        provider, body, db, api_key, channel, channel_model,
                        request_id, start_time, log_body, request_body_str,
                        user_group, group_ratios, pre_amount,
                    )
                finally:
                    # 非流式在响应返回后立即释放；流式由 generate() 释放。
                    await release_concurrency(channel.id)
                    released = True

        except Exception as e:
            latency_ms = int((time.time() - start_time) * 1000)
            public_error = concise_model_error(e)
            logger.warning(f"Channel {channel.name} failed (attempt {attempt + 1}): {public_error}")
            last_error = public_error
            failure_reasons.append(public_error)

            await mark_channel_model_runtime_unavailable(db, channel_model, last_error)
            await ChannelRouter.report_failure(
                db,
                channel,
                error=public_error,
                count_towards_channel=public_error not in {
                    "响应内容为空",
                    "流式响应内容为空",
                },
            )
            # 失败记录异步写入，不阻塞重试
            _fire_and_forget(_async_record_usage(
                api_key, channel_model, request_id, "chat",
                0, 0, latency_ms, is_stream, status="error", error_message=last_error,
                request_body=request_body_str,
            ))
            excluded_channels.append(channel.id)

        except BaseException:
            # 捕获 CancelledError/KeyboardInterrupt 等非常规异常，确保并发计数不泄漏
            if not released:
                await release_concurrency(channel.id)
            raise

    primary_error = pick_primary_failure_reason(failure_reasons, last_error)
    payload_scoped = is_request_payload_error(primary_error)
    if payload_scoped:
        # 坏报文在任何渠道都会被拒：模型与渠道没有故障，不标记不可用、不发
        # 「模型下线」告警；返回 400 让客户端 SDK 立即停止重试并修复会话。
        detail = f"请求无法被上游接受（请求内容问题，非模型故障）：{primary_error}"
    else:
        detail = model_recheck_guidance(model_name, primary_error)

    if pre_amount > 0:
        await refund_consumption(api_key, pre_amount, request_id=request_id)

    if not payload_scoped:
        await mark_model_all_channels_unavailable(db, model_name, primary_error or "所有渠道均不可用")

    raise HTTPException(status_code=400 if payload_scoped else 502, detail=detail)


async def _handle_non_stream(
    provider, body, db, api_key, channel, channel_model,
    request_id, start_time, log_body, request_body_str,
    user_group, group_ratios, pre_amount,
):
    result, effective_body, removed_params = await _call_with_optional_chat_param_retry(
        provider.chat_completions,
        body,
    )
    if removed_params and log_body:
        request_body_str = _safe_json_dumps(effective_body)
    latency_ms = int((time.time() - start_time) * 1000)

    if not has_non_empty_chat_output(result):
        await mark_channel_model_runtime_unavailable(db, channel_model, "响应内容为空")
        raise ValueError("模型返回空响应，已自动标记为不可用")

    # 回写模型名
    result["model"] = channel_model.model_name
    await mark_channel_model_runtime_available(db, channel_model)
    await mark_model_runtime_available(db, channel_model.model_name)

    usage = normalize_token_usage(result.get("usage", {}))
    prompt_tokens = usage["prompt_tokens"]
    completion_tokens = usage["completion_tokens"]
    cache_creation = usage["cache_creation_input_tokens"]
    cache_read = usage["cache_read_input_tokens"]

    # 记录响应体
    response_body_str = _safe_json_dumps(result) if log_body else None

    # 异步记录用量和渠道成功，不阻塞响应返回
    _fire_and_forget(_async_report_success(channel))
    _fire_and_forget(_async_record_usage(
        api_key, channel_model, request_id, "chat",
        prompt_tokens, completion_tokens, latency_ms, False,
        request_body=request_body_str,
        response_body=response_body_str,
        cache_creation_tokens=cache_creation,
        cache_read_tokens=cache_read,
        user_group=user_group,
        group_ratios=group_ratios,
        pre_amount=pre_amount,
    ))

    return result


async def _handle_stream(
    provider, body, db, api_key, channel, channel_model,
    request_id, start_time, log_body, request_body_str,
    user_group, group_ratios, pre_amount,
):
    collected_content = []
    collected_chunks = [] if log_body else None
    prompt_tokens = 0
    completion_tokens = 0
    cache_creation_tokens = 0
    cache_read_tokens = 0
    ttft_ms_value = None
    first_chunk_received = False
    has_structured_output = False
    (buffered_chunks, stream_iterator), effective_body, removed_params = await _call_with_optional_chat_param_retry(
        lambda request_body: _prepare_chat_stream(provider, request_body),
        body,
    )
    if removed_params and log_body:
        request_body_str = _safe_json_dumps(effective_body)

    def remember_chunk(chunk_str: str):
        nonlocal prompt_tokens, completion_tokens, cache_creation_tokens, cache_read_tokens
        nonlocal ttft_ms_value, first_chunk_received, has_structured_output
        # 记录 TTFT: 第一个有效数据 chunk 的时间
        if not first_chunk_received and chunk_str.startswith("data: ") and chunk_str.strip() != "data: [DONE]":
            ttft_ms_value = int((time.time() - start_time) * 1000)
            first_chunk_received = True
            # Prometheus TTFT 指标
            try:
                llm_ttft_seconds.labels(
                    model=channel_model.model_name,
                ).observe(ttft_ms_value / 1000.0)
            except Exception as e:
                logger.debug(f"TTFT metric recording failed: {e}")

        # 尝试从最后一个chunk中提取usage
        if chunk_str.startswith("data: ") and chunk_str.strip() != "data: [DONE]":
            try:
                chunk_data = json.loads(chunk_str[6:])
                if chunk_data.get("usage"):
                    usage = normalize_token_usage(
                        chunk_data["usage"],
                        {
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "cache_creation_input_tokens": cache_creation_tokens,
                            "cache_read_input_tokens": cache_read_tokens,
                        },
                    )
                    prompt_tokens = usage["prompt_tokens"]
                    completion_tokens = usage["completion_tokens"]
                    cache_creation_tokens = usage["cache_creation_input_tokens"]
                    cache_read_tokens = usage["cache_read_input_tokens"]
                # 收集content用于token估算
                choices = chunk_data.get("choices", [])
                if choices:
                    delta = choices[0].get("delta", {}) or {}
                    collected_content.extend(_chat_delta_text_fragments(delta))
                    if delta.get("tool_calls") or delta.get("function_call"):
                        has_structured_output = True
                # 收集完整 chunk 用于响应体记录
                if collected_chunks is not None:
                    collected_chunks.append(chunk_str)
            except (json.JSONDecodeError, KeyError, IndexError):
                pass

    async def generate():
        nonlocal completion_tokens
        # 客户端断连/取消（GeneratorExit、CancelledError）属于正常行为，
        # 不能证明渠道有问题：只结算预扣费，不计渠道失败。
        stream_aborted = False
        try:
            for chunk_str in buffered_chunks:
                yield chunk_str
                remember_chunk(chunk_str)

            async for chunk_str in stream_iterator:
                yield chunk_str
                remember_chunk(chunk_str)
        except BaseException:
            stream_aborted = True
            raise
        finally:
            # 正常结束/客户端断开都必须释放并发计数；否则配置了
            # max_concurrency 的渠道会被历史请求逐步占满并永久跳过。
            await release_concurrency(channel.id)
            latency_ms = int((time.time() - start_time) * 1000)
            # 如果上游没返回usage，简单估算
            if completion_tokens == 0 and collected_content:
                full_text = "".join(collected_content)
                completion_tokens = max(1, len(full_text) // 4)

            # 构建响应体记录(流式拼接)
            response_body_str = None
            if log_body and collected_chunks:
                full_response = "\n".join(collected_chunks)
                if len(full_response) > 10000:
                    full_response = full_response[:10000] + "...[truncated]"
                response_body_str = full_response

            has_text_output = bool("".join(collected_content).strip())
            if stream_aborted:
                # 只结算用量（error 状态会全额退回预扣费），不影响渠道健康。
                # 注意 finally 里不能 return，否则会吞掉 GeneratorExit/CancelledError。
                _fire_and_forget(_async_record_usage(
                    api_key, channel_model, request_id, "chat",
                    prompt_tokens, completion_tokens, latency_ms, True,
                    status="error",
                    error_message="客户端中断",
                    request_body=request_body_str,
                    response_body=response_body_str,
                    ttft_ms=ttft_ms_value,
                    cache_creation_tokens=cache_creation_tokens,
                    cache_read_tokens=cache_read_tokens,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    pre_amount=pre_amount,
                ))
            elif has_text_output or has_structured_output:
                await mark_channel_model_runtime_available(db, channel_model)
                await mark_model_runtime_available(db, channel_model.model_name)
                _fire_and_forget(_async_report_success(channel))
                _fire_and_forget(_async_record_usage(
                    api_key, channel_model, request_id, "chat",
                    prompt_tokens, completion_tokens, latency_ms, True,
                    request_body=request_body_str,
                    response_body=response_body_str,
                    ttft_ms=ttft_ms_value,
                    cache_creation_tokens=cache_creation_tokens,
                    cache_read_tokens=cache_read_tokens,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    pre_amount=pre_amount,
                ))
            else:
                await mark_channel_model_runtime_unavailable(db, channel_model, "流式响应内容为空")
                await ChannelRouter.report_failure(
                    db,
                    channel,
                    count_towards_channel=False,
                )
                _fire_and_forget(_async_record_usage(
                    api_key, channel_model, request_id, "chat",
                    prompt_tokens, completion_tokens, latency_ms, True,
                    status="error",
                    error_message="流式响应内容为空",
                    request_body=request_body_str,
                    response_body=response_body_str,
                    ttft_ms=ttft_ms_value,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    pre_amount=pre_amount,
                ))

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Request-Id": request_id,
            "X-Accel-Buffering": "no",
        },
    )
