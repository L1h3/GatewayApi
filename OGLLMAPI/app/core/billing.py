import uuid
import logging
from datetime import datetime, timezone

from sqlalchemy import select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings, now_shanghai
from app.core.cache import config_cache
from app.database import async_session
from app.models.api_key import ApiKey
from app.models.channel import ChannelModel
from app.models.organization import Organization
from app.models.user import User
from app.models.usage import UsageLog
from app.models.balance_adjustment import BalanceAdjustment
from app.core.channel_costs import create_channel_cost_log

settings = get_settings()
logger = logging.getLogger(__name__)

# 缓存 Token 价格系数
CACHE_READ_RATIO = 0.1     # 缓存读取按 10% 价格
CACHE_CREATION_RATIO = 1.25  # 缓存创建按 125% 价格


def _safe_round_amount(value: float) -> float:
    return round(float(value or 0.0), 6)


def _build_adjustment(
    *,
    api_key: ApiKey,
    request_id: str | None,
    task_id: str | None,
    adjustment_type: str,
    direction: str,
    amount: float,
    balance_before: float | None,
    balance_after: float | None,
    reason: str | None,
    source: str = "runtime",
    operator: str = "system",
) -> BalanceAdjustment:
    return BalanceAdjustment(
        id=str(uuid.uuid4()),
        user_id=api_key.user_id,
        org_id=api_key.org_id,
        api_key_id=api_key.id,
        request_id=request_id,
        task_id=task_id,
        adjustment_type=adjustment_type,
        direction=direction,
        amount=_safe_round_amount(amount),
        balance_before=_safe_round_amount(balance_before) if balance_before is not None else None,
        balance_after=_safe_round_amount(balance_after) if balance_after is not None else None,
        status="applied",
        reason=reason,
        source=source,
        operator=operator,
        created_at=now_shanghai(),
    )


def _price_value(obj, primary: str, *fallbacks: str) -> float:
    for name in (primary, *fallbacks):
        value = getattr(obj, name, None)
        if value not in (None, ""):
            try:
                return float(value or 0.0)
            except (TypeError, ValueError):
                continue
    return 0.0


def _pricing_mode(channel_model: ChannelModel) -> str:
    mode = getattr(channel_model, "pricing_mode", None)
    if mode:
        return mode
    if _price_value(channel_model, "sale_per_second", "cost_per_second") > 0:
        return "second"
    if _price_value(channel_model, "sale_per_request", "price_per_request", "cost_per_request") > 0:
        return "request"
    return "token"


def is_billable_usage_status(status: str | None) -> bool:
    return (status or "success") in {"success", "running"}


def _pricing_snapshots(channel_model: ChannelModel) -> dict:
    return {
        "pricing_mode_snapshot": _pricing_mode(channel_model),
        "markup_ratio_snapshot": _price_value(channel_model, "markup_ratio"),
        "cost_input_snapshot": _price_value(channel_model, "cost_input", "input_price"),
        "cost_output_snapshot": _price_value(channel_model, "cost_output", "output_price"),
        "cost_cache_creation_snapshot": _price_value(channel_model, "cost_cache_creation"),
        "cost_cache_read_snapshot": _price_value(channel_model, "cost_cache_read"),
        "cost_per_request_snapshot": _price_value(channel_model, "cost_per_request", "price_per_request"),
        "cost_per_second_snapshot": _price_value(channel_model, "cost_per_second"),
        "cap_input_snapshot": _price_value(channel_model, "cap_input", "price_cap_input"),
        "cap_output_snapshot": _price_value(channel_model, "cap_output", "price_cap_output"),
        "cap_cache_creation_snapshot": _price_value(channel_model, "cap_cache_creation"),
        "cap_cache_read_snapshot": _price_value(channel_model, "cap_cache_read"),
        "cap_per_request_snapshot": _price_value(channel_model, "cap_per_request", "price_cap_request"),
        "cap_per_second_snapshot": _price_value(channel_model, "cap_per_second"),
        "sale_input_snapshot": _price_value(channel_model, "sale_input", "input_price"),
        "sale_output_snapshot": _price_value(channel_model, "sale_output", "output_price"),
        "sale_cache_creation_snapshot": _price_value(channel_model, "sale_cache_creation"),
        "sale_cache_read_snapshot": _price_value(channel_model, "sale_cache_read"),
        "sale_per_request_snapshot": _price_value(channel_model, "sale_per_request", "price_per_request"),
        "sale_per_second_snapshot": _price_value(channel_model, "sale_per_second"),
    }


def _has_price_attr(obj, name: str) -> bool:
    return hasattr(obj, name)


def calculate_cost(
    channel_model: ChannelModel,
    prompt_tokens: int,
    completion_tokens: int,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
    billed_requests: int = 0,
    billed_seconds: int = 0,
    user_group: str = "",
    group_ratios: dict | None = None,
) -> tuple[float, float]:
    """计算成本和计费

    Returns:
        (cost, charge): 上游成本估算(¥), 用户计费(¥)
    """
    # 用户组倍率
    group_ratio = 1.0
    if user_group and group_ratios:
        group_ratio = group_ratios.get(user_group, 1.0)

    mode = _pricing_mode(channel_model)

    if mode == "request":
        requests = billed_requests or 1
        cost_per_request = _price_value(channel_model, "cost_per_request", "price_per_request")
        sale_per_request = _price_value(channel_model, "sale_per_request", "price_per_request")
        if not _has_price_attr(channel_model, "sale_per_request") and _has_price_attr(channel_model, "price_per_request"):
            sale_per_request *= _get_markup_rate()
        cost = cost_per_request * requests
        charge = sale_per_request * requests * group_ratio
        return round(cost, 6), round(charge, 6)

    if mode == "second":
        seconds = max(0, billed_seconds)
        cost_per_second = _price_value(channel_model, "cost_per_second")
        sale_per_second = _price_value(channel_model, "sale_per_second")
        cost = cost_per_second * seconds
        charge = sale_per_second * seconds * group_ratio
        return round(cost, 6), round(charge, 6)

    # 按 token 计费
    cost_inp = _price_value(channel_model, "cost_input", "input_price")
    cost_out = _price_value(channel_model, "cost_output", "output_price")
    sale_inp = _price_value(channel_model, "sale_input", "input_price")
    sale_out = _price_value(channel_model, "sale_output", "output_price")
    if (
        not _has_price_attr(channel_model, "sale_input")
        and not _has_price_attr(channel_model, "sale_output")
        and (_has_price_attr(channel_model, "input_price") or _has_price_attr(channel_model, "output_price"))
    ):
        markup = _get_markup_rate()
        sale_inp *= markup
        sale_out *= markup
    cost_cache_creation = _price_value(channel_model, "cost_cache_creation")
    cost_cache_read = _price_value(channel_model, "cost_cache_read")
    sale_cache_creation = _price_value(channel_model, "sale_cache_creation")
    sale_cache_read = _price_value(channel_model, "sale_cache_read")

    # 非缓存的输入 Token = 总输入 - 缓存读取 - 缓存创建
    regular_prompt = max(0, prompt_tokens - cache_read_tokens - cache_creation_tokens)

    # 成本估算（用于利润分析），未显式配置缓存价时退回比例估算
    effective_cost_cache_read = cost_cache_read or (cost_inp * CACHE_READ_RATIO)
    effective_cost_cache_creation = cost_cache_creation or (cost_inp * CACHE_CREATION_RATIO)
    cost = (
        regular_prompt * cost_inp / 1_000_000
        + completion_tokens * cost_out / 1_000_000
        + cache_read_tokens * effective_cost_cache_read / 1_000_000
        + cache_creation_tokens * effective_cost_cache_creation / 1_000_000
    )

    # 原厂公开价只作为展示/对照参考，真实收入按平台售价结算。
    eff_inp = sale_inp
    eff_out = sale_out
    eff_cache_read = sale_cache_read or (eff_inp * CACHE_READ_RATIO)
    eff_cache_creation = sale_cache_creation or (eff_inp * CACHE_CREATION_RATIO)

    charge = (
        regular_prompt * eff_inp / 1_000_000
        + completion_tokens * eff_out / 1_000_000
        + cache_read_tokens * eff_cache_read / 1_000_000
        + cache_creation_tokens * eff_cache_creation / 1_000_000
    ) * group_ratio

    return round(cost, 6), round(charge, 6)


def _get_markup_rate() -> float:
    """获取全局计费倍率（优先读 DB markup_rate，回退到 env PRICING_MULTIPLIER）"""
    cached = config_cache.get("markup_rate")
    if cached is not None:
        return cached

    # 同步上下文无法 await，先返回 env 值；异步场景由 _async_load_markup_rate 填充缓存
    return settings.PRICING_MULTIPLIER


async def async_get_markup_rate() -> float:
    """异步获取全局计费倍率（带 DB 查询和缓存）"""
    cached = config_cache.get("markup_rate")
    if cached is not None:
        return cached

    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    try:
        async with async_session() as db:
            result = await db.execute(
                sa_select(SystemConfig).where(SystemConfig.key == "markup_rate")
            )
            row = result.scalar_one_or_none()
            if row:
                val = float(row.value)
                if val > 0:
                    config_cache.set("markup_rate", val)
                    return val
    except Exception as e:
        logger.debug(f"Failed to read markup_rate from DB: {e}")

    val = settings.PRICING_MULTIPLIER
    config_cache.set("markup_rate", val)
    return val


# ── 预扣费机制 ──

async def pre_consume(
    api_key: ApiKey,
    channel_model: ChannelModel,
    estimated_prompt_tokens: int = 0,
    estimated_output_tokens: int = 4096,
    estimated_requests: int = 0,
    estimated_seconds: int = 0,
    user_group: str = "",
    group_ratios: dict | None = None,
    request_id: str | None = None,
    task_id: str | None = None,
    reason: str | None = None,
) -> dict:
    """预扣费：在转发上游前按估算 token 预扣余额

    Returns: {"pre_id": str, "amount": float} 或 raise HTTPException(402)
    """
    from fastapi import HTTPException

    # 确保 markup_rate 缓存已从 DB 加载
    await async_get_markup_rate()

    # 按次计费模型直接用固定价，token 模型按估算输出预扣
    mode = _pricing_mode(channel_model)
    if mode == "request":
        _, estimated_charge = calculate_cost(
            channel_model, 0, 0,
            billed_requests=estimated_requests or 1,
            user_group=user_group, group_ratios=group_ratios,
        )
    elif mode == "second":
        _, estimated_charge = calculate_cost(
            channel_model, 0, 0,
            billed_seconds=max(0, estimated_seconds),
            user_group=user_group, group_ratios=group_ratios,
        )
    else:
        _, estimated_charge = calculate_cost(
            channel_model, max(0, estimated_prompt_tokens), max(0, estimated_output_tokens),
            user_group=user_group, group_ratios=group_ratios,
        )

    if estimated_charge <= 0:
        return {"pre_id": "", "amount": 0}

    # 原子预扣：单条 UPDATE ... WHERE balance >= amount（无 SELECT FOR UPDATE，不持行锁）
    pre_id = str(uuid.uuid4())
    from sqlalchemy import text
    async with async_session() as db:
        if api_key.org_id:
            result = await db.execute(
                text("UPDATE organizations SET balance = balance - :amt WHERE id = :oid AND balance >= :amt RETURNING balance + :amt AS before, balance AS after"),
                {"amt": estimated_charge, "oid": api_key.org_id},
            )
            row = result.fetchone()
            if not row:
                raise HTTPException(status_code=402, detail="平台组织账户余额不足，请充值后再试")
            balance_before, balance_after = float(row[0]), float(row[1])
        elif api_key.user_id:
            result = await db.execute(
                text("UPDATE users SET balance = balance - :amt WHERE id = :uid AND balance >= :amt RETURNING balance + :amt AS before, balance AS after"),
                {"amt": estimated_charge, "uid": api_key.user_id},
            )
            row = result.fetchone()
            if not row:
                # This is the platform wallet used to pay for the public model
                # price.  It is intentionally explicit because it is unrelated
                # to the selected upstream channel's own balance.
                raise HTTPException(status_code=402, detail="平台个人账户余额不足，请充值后再试")
            balance_before, balance_after = float(row[0]), float(row[1])
        else:
            balance_before = None
            balance_after = None
        db.add(
            _build_adjustment(
                api_key=api_key,
                request_id=request_id,
                task_id=task_id,
                adjustment_type="pre_consume",
                direction="debit",
                amount=estimated_charge,
                balance_before=balance_before,
                balance_after=balance_after,
                reason=reason or "预扣请求费用",
            )
        )
        await db.commit()

    return {"pre_id": pre_id, "amount": estimated_charge}


async def settle_consumption(
    api_key: ApiKey,
    pre_amount: float,
    actual_charge: float,
    request_id: str | None = None,
    task_id: str | None = None,
    reason: str | None = None,
):
    """结算：实际 < 预扣退差额，实际 > 预扣补扣（原子 UPDATE，无行级锁）"""
    diff = actual_charge - pre_amount
    if abs(diff) < 0.000001:
        return  # 无差异

    from sqlalchemy import text
    async with async_session() as db:
        balance_before = None
        balance_after = None
        # diff > 0 补扣，diff < 0 退款（balance -= diff，即 balance += abs(diff)）
        if api_key.org_id:
            result = await db.execute(
                text("UPDATE organizations SET balance = balance - :diff WHERE id = :oid RETURNING balance + :diff AS before, balance AS after"),
                {"diff": diff, "oid": api_key.org_id},
            )
            row = result.fetchone()
            if row:
                balance_before, balance_after = float(row[0]), float(row[1])
        elif api_key.user_id:
            result = await db.execute(
                text("UPDATE users SET balance = balance - :diff WHERE id = :uid RETURNING balance + :diff AS before, balance AS after"),
                {"diff": diff, "uid": api_key.user_id},
            )
            row = result.fetchone()
            if row:
                balance_before, balance_after = float(row[0]), float(row[1])
        db.add(
            _build_adjustment(
                api_key=api_key,
                request_id=request_id,
                task_id=task_id,
                adjustment_type="settle_charge" if diff > 0 else "settle_refund",
                direction="debit" if diff > 0 else "credit",
                amount=abs(diff),
                balance_before=balance_before,
                balance_after=balance_after,
                reason=reason or "预扣与实际费用结算",
            )
        )
        await db.commit()


async def refund_consumption(
    api_key: ApiKey,
    pre_amount: float,
    request_id: str | None = None,
    task_id: str | None = None,
    reason: str | None = None,
):
    """上游失败时全额退还预扣金额（原子 UPDATE，无行级锁）"""
    if pre_amount <= 0:
        return
    from sqlalchemy import text
    async with async_session() as db:
        balance_before = None
        balance_after = None
        if api_key.org_id:
            result = await db.execute(
                text("UPDATE organizations SET balance = balance + :amt WHERE id = :oid RETURNING balance - :amt AS before, balance AS after"),
                {"amt": pre_amount, "oid": api_key.org_id},
            )
            row = result.fetchone()
            if row:
                balance_before, balance_after = float(row[0]), float(row[1])
        elif api_key.user_id:
            result = await db.execute(
                text("UPDATE users SET balance = balance + :amt WHERE id = :uid RETURNING balance - :amt AS before, balance AS after"),
                {"amt": pre_amount, "uid": api_key.user_id},
            )
            row = result.fetchone()
            if row:
                balance_before, balance_after = float(row[0]), float(row[1])
        db.add(
            _build_adjustment(
                api_key=api_key,
                request_id=request_id,
                task_id=task_id,
                adjustment_type="refund",
                direction="credit",
                amount=pre_amount,
                balance_before=balance_before,
                balance_after=balance_after,
                reason=reason or "上游失败退款",
            )
        )
        await db.commit()


async def update_usage_log_by_request_id(
    db: AsyncSession,
    request_id: str | None,
    *,
    status: str | None = None,
    error_message: str | None = None,
    charge: float | None = None,
    cost: float | None = None,
    charge_source: str | None = None,
) -> UsageLog | None:
    if not request_id:
        return None

    result = await db.execute(
        select(UsageLog)
        .where(UsageLog.request_id == request_id)
        .order_by(UsageLog.created_at.desc())
        .limit(1)
    )
    log = result.scalar_one_or_none()
    if not log:
        return None

    if status is not None:
        log.status = status
        if not is_billable_usage_status(status) and charge is None:
            log.charge = 0.0
    if error_message is not None:
        log.error_message = error_message[:2000] if error_message else None
    if charge is not None:
        log.charge = round(float(charge), 6)
    if cost is not None:
        log.cost = round(float(cost), 6)
    if charge_source is not None:
        log.charge_source = charge_source
    await db.flush()
    if status == "success" and charge > 0:
        try:
            from app.core.distribution import create_api_usage_revenue_event
            await create_api_usage_revenue_event(db, log)
        except Exception as e:
            logger.warning(f"Distribution API usage event failed: {e}")
        try:
            from app.core.invitations import release_due_invite_rewards
            await release_due_invite_rewards(db, operator="usage_activity_release")
        except Exception as e:
            logger.warning(f"Invite reward activity release failed: {e}")
    return log


# ── 用量记录 ──

async def record_usage(
    db: AsyncSession,
    api_key: ApiKey,
    channel_model: ChannelModel,
    request_id: str,
    request_type: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    is_stream: bool,
    status: str = "success",
    error_message: str | None = None,
    request_body: str | None = None,
    response_body: str | None = None,
    ttft_ms: int | None = None,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
    billed_requests: int = 0,
    billed_seconds: int = 0,
    user_group: str = "",
    group_ratios: dict | None = None,
    apply_balance_charge: bool = True,
    apply_channel_cost_log: bool = True,
) -> UsageLog:
    """记录用量并扣费（含缓存 token + 分组倍率）"""
    # 确保 markup_rate 缓存已从 DB 加载
    await async_get_markup_rate()

    cost, charge = calculate_cost(
        channel_model, prompt_tokens, completion_tokens,
        cache_creation_tokens=cache_creation_tokens,
        cache_read_tokens=cache_read_tokens,
        billed_requests=billed_requests,
        billed_seconds=billed_seconds,
        user_group=user_group,
        group_ratios=group_ratios,
    )

    if response_body and len(response_body) > 10000:
        response_body = response_body[:10000] + "...[truncated]"

    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    # free 模式：强制零计费
    if charge_mode == "free":
        charge = 0.0

    mode = _pricing_mode(channel_model)
    if mode in ("second", "tiered_second"):
        billing_unit = "second"
    elif mode == "request":
        billing_unit = "request"
    else:
        billing_unit = "token"
    is_billable_status = is_billable_usage_status(status)
    if not is_billable_status:
        charge = 0.0
        billed_requests = 0
        billed_seconds = 0

    # 非 token 计费模型不记录 token 数（上游可能返回虚假 token，避免统计污染）
    if billing_unit in {"request", "second"}:
        prompt_tokens = 0
        completion_tokens = 0

    snapshot_kwargs = _pricing_snapshots(channel_model)
    billed_requests = billed_requests or (1 if mode == "request" and is_billable_status else 0)
    billed_seconds = billed_seconds or 0

    log = UsageLog(
        id=str(uuid.uuid4()),
        request_id=request_id,
        api_key_id=api_key.id,
        user_id=api_key.user_id,
        org_id=api_key.org_id,
        channel_id=channel_model.channel_id,
        model=channel_model.model_name,
        upstream_model=channel_model.upstream_model,
        request_type=request_type,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        cost=cost,
        charge=charge,
        billing_unit=billing_unit,
        status=status,
        latency_ms=latency_ms,
        is_stream=is_stream,
        error_message=error_message,
        request_body=request_body,
        response_body=response_body,
        ttft_ms=ttft_ms,
        cache_creation_tokens=cache_creation_tokens,
        cache_read_tokens=cache_read_tokens,
        billed_requests=billed_requests,
        billed_seconds=billed_seconds,
        created_at=now_shanghai(),
        charge_source="free" if charge == 0 else "balance",
        **snapshot_kwargs,
    )
    db.add(log)

    # ApiKey.used_amount 更新延迟到事务提交后单独执行，避免与 UsageLog INSERT 的 FK 检查
    # 在同一事务中互相阻塞（高并发下是死锁/排队的主因）
    if is_billable_status and charge > 0:
        log._pending_apikey_charge = charge  # 由调用方在 commit 后执行

        if not apply_balance_charge:
            charged_from_subscription = False
        elif charge_mode == "balance":
            # 强制走余额，跳过订阅
            charged_from_subscription = False
        else:
            # auto 模式：优先从订阅配额扣减；配额不足时回落到余额
            charged_from_subscription = await _try_charge_subscription(
                db, api_key.user_id,
                tokens=prompt_tokens + completion_tokens,
                amount=charge,
            )

        if charged_from_subscription:
            log.charge_source = "subscription"

        if apply_balance_charge and not charged_from_subscription:
            # 从余额扣
            balance_before = None
            balance_after = None
            if api_key.org_id:
                result = await db.execute(
                    sa_update(Organization).where(Organization.id == api_key.org_id)
                    .values(balance=Organization.balance - charge)
                    .returning((Organization.balance + charge).label("before"), Organization.balance.label("after"))
                )
                row = result.fetchone()
                if row:
                    balance_before, balance_after = float(row[0]), float(row[1])
                org_obj = getattr(api_key, "__dict__", {}).get("organization")
                _check_low_balance_async(
                    org_obj.name if org_obj else api_key.org_id,
                    balance_after if balance_after is not None else 0,
                    is_org=True,
                )
            elif api_key.user_id:
                result = await db.execute(
                    sa_update(User).where(User.id == api_key.user_id)
                    .values(balance=User.balance - charge)
                    .returning((User.balance + charge).label("before"), User.balance.label("after"))
                )
                row = result.fetchone()
                if row:
                    balance_before, balance_after = float(row[0]), float(row[1])
                user_obj = getattr(api_key, "__dict__", {}).get("user")
                _check_low_balance_async(
                    user_obj.username if user_obj else api_key.user_id,
                    balance_after if balance_after is not None else 0,
                    is_org=False,
                )
            db.add(
                _build_adjustment(
                    api_key=api_key,
                    request_id=request_id,
                    task_id=None,
                    adjustment_type="usage_charge",
                    direction="debit",
                    amount=charge,
                    balance_before=balance_before,
                    balance_after=balance_after,
                    reason=f"{request_type} 用量扣费",
                )
            )

    # channel_cost_log 延迟到主事务外执行（避免 ORM eager loading 导致高并发死锁）
    if apply_channel_cost_log and is_billable_status and cost > 0:
        log._pending_channel_cost = {
            "api_key": api_key, "channel_model": channel_model,
            "request_id": request_id, "request_type": request_type,
            "cost_amount": cost, "billing_unit": billing_unit,
            "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
            "cache_creation_tokens": cache_creation_tokens, "cache_read_tokens": cache_read_tokens,
            "billed_requests": billed_requests, "billed_seconds": billed_seconds,
        }

    await db.flush()
    if is_billable_status and charge > 0:
        try:
            from app.core.distribution import create_api_usage_revenue_event
            await create_api_usage_revenue_event(db, log)
        except Exception as e:
            logger.warning(f"Distribution API usage event failed: {e}")
        try:
            from app.core.invitations import release_due_invite_rewards
            await release_due_invite_rewards(db, operator="usage_activity_release")
        except Exception as e:
            logger.warning(f"Invite reward activity release failed: {e}")
    return log


async def sync_record_and_settle(
    api_key, channel_model, request_id, request_type,
    prompt_tokens, completion_tokens, latency_ms, is_stream,
    status="success", error_message=None,
    request_body=None, response_body=None, ttft_ms=None,
    cache_creation_tokens=0, cache_read_tokens=0,
    billed_requests=0, billed_seconds=0,
    user_group="", group_ratios=None,
    pre_amount=0.0,
    apply_balance_charge=True,
):
    """同步记录用量并结算（保证计费不丢失）

    三步拆分事务，避免高并发死锁:
    1. INSERT UsageLog（轻量事务，快速释放）
    2. UPDATE ApiKey.used_amount + channel_cost_log（独立事务）
    3. settle_consumption 多退少补（独立事务）
    """
    import asyncio
    skip_balance = pre_amount > 0
    if skip_balance:
        apply_balance_charge = False
    max_retries = 3
    log = None

    # 步骤1: 写 UsageLog
    for attempt in range(max_retries):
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
                    billed_requests=billed_requests,
                    billed_seconds=billed_seconds,
                    user_group=user_group,
                    group_ratios=group_ratios,
                    apply_balance_charge=apply_balance_charge,
                )
                await db.commit()
            break
        except Exception as e:
            if attempt < max_retries - 1 and "deadlock" in str(e).lower():
                logger.warning(f"Deadlock in usage recording (attempt {attempt + 1}), retrying")
                await asyncio.sleep(0.05 * (attempt + 1))
                continue
            logger.error(f"Usage recording failed after {attempt + 1} attempts: {e}")
            if pre_amount > 0:
                try:
                    await refund_consumption(
                        api_key,
                        pre_amount,
                        request_id=request_id,
                        reason=f"{request_type} 用量记录失败，退还预扣费用",
                    )
                except Exception as refund_error:
                    logger.error("Precharge refund after usage recording failure failed: %s", refund_error)
            return

    # 步骤2: 拆出的轻量更新
    if log is not None:
        from sqlalchemy import text
        pending_charge = getattr(log, "_pending_apikey_charge", 0)
        pending_cost = getattr(log, "_pending_channel_cost", None)
        try:
            async with async_session() as db2:
                if pending_charge > 0:
                    await db2.execute(
                        text("UPDATE api_keys SET used_amount = used_amount + :charge WHERE id = :kid"),
                        {"charge": pending_charge, "kid": api_key.id},
                    )
                if pending_cost:
                    await create_channel_cost_log(db2, status="confirmed", **pending_cost)
                await db2.commit()
        except Exception as e:
            logger.warning(f"Post-billing updates failed (non-critical): {e}")

    # 步骤3: 预扣费结算
    if pre_amount > 0 and log is not None:
        for attempt in range(max_retries):
            try:
                actual_charge = log.charge if is_billable_usage_status(status) else 0.0
                await settle_consumption(api_key, pre_amount, actual_charge, request_id=request_id)
                break
            except Exception as e:
                if attempt < max_retries - 1 and "deadlock" in str(e).lower():
                    logger.warning(f"Deadlock in settlement (attempt {attempt + 1}), retrying")
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                logger.error(f"Settlement failed after {attempt + 1} attempts: {e}")

    return log


async def is_maintenance_mode() -> bool:
    """检查是否处于维护模式（带内存缓存，300s TTL）"""
    cached = config_cache.get("maintenance_mode")
    if cached is not None:
        return cached

    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    try:
        async with async_session() as db:
            result = await db.execute(
                sa_select(SystemConfig).where(SystemConfig.key == "maintenance_mode")
            )
            row = result.scalar_one_or_none()
            val = row is not None and row.value.lower() in ("true", "1", "yes")
            config_cache.set("maintenance_mode", val)
            return val
    except Exception as e:
        logger.debug(f"Failed to check maintenance_mode config: {e}")
        return False


async def get_default_rpm() -> int:
    """获取新用户默认 RPM 限制（带缓存）"""
    cached = config_cache.get("default_rpm")
    if cached is not None:
        return cached

    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    try:
        async with async_session() as db:
            result = await db.execute(
                sa_select(SystemConfig).where(SystemConfig.key == "default_rpm")
            )
            row = result.scalar_one_or_none()
            val = int(row.value) if row else 20
            config_cache.set("default_rpm", val)
            return val
    except Exception:
        return 20


async def get_default_quota() -> float:
    """获取新用户默认额度（带缓存）"""
    cached = config_cache.get("default_quota")
    if cached is not None:
        return cached

    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    try:
        async with async_session() as db:
            result = await db.execute(
                sa_select(SystemConfig).where(SystemConfig.key == "default_quota")
            )
            row = result.scalar_one_or_none()
            val = float(row.value) if row else -1
            config_cache.set("default_quota", val)
            return val
    except Exception:
        return -1


async def get_media_generation_limit() -> int:
    """获取图片/视频生成的用户级分钟请求上限（带缓存）。"""
    cache_key = "media_generation_limit_per_minute"
    cached = config_cache.get(cache_key)
    if cached is not None:
        return cached

    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    fallback = int(getattr(settings, "MEDIA_GENERATION_LIMIT_PER_MINUTE", 3) or 3)
    try:
        async with async_session() as db:
            result = await db.execute(
                sa_select(SystemConfig).where(SystemConfig.key == cache_key)
            )
            row = result.scalar_one_or_none()
            val = int(row.value) if row and row.value not in (None, "") else fallback
            val = max(1, val)
            config_cache.set(cache_key, val)
            return val
    except Exception:
        return fallback


async def is_log_request_body_enabled() -> bool:
    """检查是否启用了请求体记录（带内存缓存，300s TTL）"""
    cached = config_cache.get("log_request_body")
    if cached is not None:
        return cached

    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    try:
        async with async_session() as db:
            result = await db.execute(
                sa_select(SystemConfig).where(SystemConfig.key == "log_request_body")
            )
            row = result.scalar_one_or_none()
            val = row is not None and row.value.lower() in ("true", "1", "yes")
            config_cache.set("log_request_body", val)
            return val
    except Exception as e:
        logger.debug(f"Failed to check log_request_body config: {e}")
        return False


async def _try_charge_subscription(
    db: AsyncSession,
    user_id: str,
    tokens: int,
    amount: float,
) -> bool:
    """尝试从订阅配额扣减。返回 True 表示成功扣减（余额不需再扣），False 表示无有效订阅或配额不足。"""
    if not user_id:
        return False
    try:
        from app.models.subscription import UserSubscription, SubscriptionPlan
        from datetime import datetime as dt, timezone

        result = await db.execute(
            select(UserSubscription)
            .where(
                UserSubscription.user_id == user_id,
                UserSubscription.status == "active",
                UserSubscription.current_period_end >= now_shanghai(),
            )
            .limit(1)
        )
        sub = result.scalar_one_or_none()
        if not sub:
            return False

        plan_result = await db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.id == sub.plan_id)
        )
        plan = plan_result.scalar_one_or_none()
        if not plan:
            return False

        # 检查配额（quota=0 代表无限）
        if plan.quota_tokens > 0 and sub.used_tokens + tokens > plan.quota_tokens:
            return False
        if plan.quota_amount > 0 and sub.used_amount + amount > plan.quota_amount:
            return False

        # 扣减订阅配额
        from sqlalchemy import update as _sa_update
        await db.execute(
            _sa_update(UserSubscription)
            .where(UserSubscription.id == sub.id)
            .values(
                used_tokens=UserSubscription.used_tokens + tokens,
                used_requests=UserSubscription.used_requests + 1,
                used_amount=UserSubscription.used_amount + amount,
            )
        )
        return True
    except Exception as e:
        logger.debug(f"Subscription charge failed for user {user_id}: {e}")
        return False


def _check_low_balance_async(name: str, balance: float, is_org: bool):
    import asyncio
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(_do_low_balance_check(name, balance, is_org))
    except RuntimeError:
        logger.debug("No event loop available for low balance check")


async def _do_low_balance_check(name: str, balance: float, is_org: bool):
    from sqlalchemy import select as sa_select
    from app.models.config import SystemConfig
    from app.core.alerts import send_low_balance_alert

    try:
        config_key = "alert_low_balance" if is_org else "alert_user_low_balance"
        enabled_key = "alert_low_balance_enabled" if is_org else "alert_user_low_balance_enabled"
        enabled = config_cache.get(enabled_key)
        if enabled is None:
            async with async_session() as db:
                result = await db.execute(
                    sa_select(SystemConfig).where(SystemConfig.key == enabled_key)
                )
                row = result.scalar_one_or_none()
                enabled = True if row is None else str(row.value).strip().lower() in ("true", "1", "yes", "on")
                config_cache.set(enabled_key, enabled)
        if not enabled:
            return

        threshold = config_cache.get(config_key)
        if threshold is None:
            async with async_session() as db:
                result = await db.execute(
                    sa_select(SystemConfig).where(SystemConfig.key == config_key)
                )
                row = result.scalar_one_or_none()
                threshold = float(row.value) if row else 10.0
                config_cache.set(config_key, threshold)

        if balance <= threshold:
            await send_low_balance_alert(name, balance, threshold, is_org)
    except Exception as e:
        logger.debug(f"Low balance check failed for {name}: {e}")
