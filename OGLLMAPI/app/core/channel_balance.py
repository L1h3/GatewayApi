from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.config import now_shanghai
from app.core.json_safety import finite_optional_float


DEFAULT_BALANCE_CURRENCY = "CNY"
DEFAULT_LOW_THRESHOLD = 200.0
BALANCE_ACCOUNT_TYPE_THIRD_PARTY = "third_party"
BALANCE_ACCOUNT_TYPE_SELF_HOSTED = "self_hosted"
BALANCE_MONITORING_DISABLED = "disabled"
BALANCE_MONITORING_MANUAL = "manual"
BALANCE_MONITORING_API_SYNC = "api_sync"


def normalize_channel_balance_configuration(channel) -> None:
    """标准化渠道余额监控配置，避免余额单位与运行时风控混用。"""
    account_type = str(
        getattr(channel, "balance_account_type", BALANCE_ACCOUNT_TYPE_THIRD_PARTY)
        or BALANCE_ACCOUNT_TYPE_THIRD_PARTY
    ).strip().lower()
    if account_type not in {BALANCE_ACCOUNT_TYPE_THIRD_PARTY, BALANCE_ACCOUNT_TYPE_SELF_HOSTED}:
        account_type = BALANCE_ACCOUNT_TYPE_THIRD_PARTY
    channel.balance_account_type = account_type

    mode = str(
        getattr(channel, "balance_monitoring_mode", BALANCE_MONITORING_DISABLED)
        or BALANCE_MONITORING_DISABLED
    ).strip().lower()
    if mode not in {
        BALANCE_MONITORING_DISABLED,
        BALANCE_MONITORING_MANUAL,
        BALANCE_MONITORING_API_SYNC,
    }:
        mode = BALANCE_MONITORING_DISABLED

    # 自建资源没有上游账户余额，禁止把余额不足误判成路由故障。
    if account_type == BALANCE_ACCOUNT_TYPE_SELF_HOSTED:
        mode = BALANCE_MONITORING_DISABLED
    channel.balance_monitoring_mode = mode

    # 余额监控一旦启用，就始终参与路由保护：余额耗尽时只跳过当前渠道，
    # 不把渠道永久设为停用。历史开关字段保留为兼容数据，但不再决定行为。
    channel.balance_check_enabled = mode != BALANCE_MONITORING_DISABLED
    channel.auto_disable_on_exhausted = False

    unit = str(
        getattr(channel, "balance_unit", None)
        or getattr(channel, "reported_balance_currency", None)
        or DEFAULT_BALANCE_CURRENCY
    ).strip()
    channel.balance_unit = unit or DEFAULT_BALANCE_CURRENCY
    # 兼容旧字段，旧客户端仍可读取余额单位。
    channel.reported_balance_currency = channel.balance_unit


def _is_cny_unit(channel) -> bool:
    unit = str(
        getattr(channel, "balance_unit", None)
        or getattr(channel, "reported_balance_currency", None)
        or ""
    ).strip().upper()
    return unit in {"CNY", "RMB", "人民币", "¥"}


def refresh_channel_balance(channel) -> None:
    """基于当前渠道字段刷新余额相关状态。

    余额只按上游账户原始单位保存，例如 CNY、USD 或积分；不会擅自换算成人民币。
    当前没有可信的上游实时扣减流水时，不把平台成本统计伪装成余额扣减。
    """
    now = now_shanghai()
    normalize_channel_balance_configuration(channel)

    if (
        getattr(channel, "balance_account_type", None) == BALANCE_ACCOUNT_TYPE_SELF_HOSTED
        or getattr(channel, "balance_monitoring_mode", None) == BALANCE_MONITORING_DISABLED
    ):
        channel.estimated_balance = None
        channel.estimated_balance_updated_at = None
        channel.balance_freshness_status = "not_applicable"
        channel.balance_status = "not_applicable"
        channel.balance = None
        return

    if getattr(channel, "reported_balance", None) is None and getattr(channel, "balance", None) is not None:
        channel.reported_balance = finite_optional_float(channel.balance)
        channel.reported_balance_source = channel.reported_balance_source or "manual"
        channel.reported_balance_updated_at = channel.reported_balance_updated_at or now

    if getattr(channel, "low_balance_threshold", None) is None:
        channel.low_balance_threshold = DEFAULT_LOW_THRESHOLD

    reported = getattr(channel, "reported_balance", None)
    reported_at = getattr(channel, "reported_balance_updated_at", None)
    reported_number = finite_optional_float(reported)

    if reported_number is None:
        channel.estimated_balance = None
        channel.estimated_balance_updated_at = None
        channel.balance_freshness_status = "unknown"
        channel.balance_status = "unknown"
        channel.balance = None
        return

    estimated = getattr(channel, "estimated_balance", None)
    estimated_updated_at = getattr(channel, "estimated_balance_updated_at", None)
    if estimated is None or (reported_at and (estimated_updated_at is None or estimated_updated_at < reported_at)):
        channel.estimated_balance = round(reported_number, 6)
        channel.estimated_balance_updated_at = reported_at or now

    channel.balance = channel.estimated_balance

    if not reported_at:
        channel.balance_freshness_status = "unknown"
    else:
        age = now - reported_at
        if age <= timedelta(hours=24):
            channel.balance_freshness_status = "fresh"
        elif age <= timedelta(hours=72):
            channel.balance_freshness_status = "stale"
        else:
            channel.balance_freshness_status = "expired"

    low = finite_optional_float(getattr(channel, "low_balance_threshold", DEFAULT_LOW_THRESHOLD)) or 0.0
    estimated = finite_optional_float(channel.estimated_balance) or 0.0

    if estimated <= 0:
        channel.balance_status = "exhausted"
    elif low > 0 and estimated <= low:
        channel.balance_status = "low"
    else:
        channel.balance_status = "normal"



def evaluate_channel_balance_guard(channel, estimated_cost: float = 0.0, long_task: bool = False) -> tuple[bool, str | None]:
    """返回渠道余额风控结论。

    Returns:
        (allowed, reason)
    """
    normalize_channel_balance_configuration(channel)
    if (
        getattr(channel, "balance_monitoring_mode", None) == BALANCE_MONITORING_DISABLED
        or getattr(channel, "balance_account_type", None) == BALANCE_ACCOUNT_TYPE_SELF_HOSTED
    ):
        refresh_channel_balance(channel)
        return True, None

    refresh_channel_balance(channel)

    balance_status = getattr(channel, "balance_status", None)
    estimated_balance = getattr(channel, "estimated_balance", None)
    estimated_balance_number = finite_optional_float(estimated_balance)

    if balance_status == "exhausted":
        return False, "渠道余额已耗尽"

    # 请求预估成本当前以人民币成本记录，只有上游余额也是 CNY 时才可比较。
    # 积分、次数等单位不能与 CNY 直接比较，只能使用余额是否耗尽与阈值状态。
    if (
        estimated_cost > 0
        and estimated_balance_number is not None
        and _is_cny_unit(channel)
        and estimated_balance_number < estimated_cost
    ):
        current_balance = estimated_balance_number or 0.0
        return False, f"渠道估算余额不足，预计成本 ¥{estimated_cost:.4f}，当前估算余额 ¥{current_balance:.4f}"

    return True, None
