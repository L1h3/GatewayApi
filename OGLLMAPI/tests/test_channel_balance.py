from datetime import timedelta
from types import SimpleNamespace

from app.config import now_shanghai
from app.core.channel_balance import evaluate_channel_balance_guard


def _channel(
    *,
    reported_balance,
    reported_age: timedelta | None = None,
    critical_threshold: float = 50.0,
    low_threshold: float = 200.0,
    account_type: str = "third_party",
    monitoring_mode: str = "manual",
    balance_unit: str = "CNY",
):
    reported_at = now_shanghai() - reported_age if reported_age is not None else None
    return SimpleNamespace(
        balance_account_type=account_type,
        balance_monitoring_mode=monitoring_mode,
        balance_unit=balance_unit,
        balance_check_enabled=monitoring_mode != "disabled",
        balance=None,
        reported_balance=reported_balance,
        reported_balance_currency=None,
        reported_balance_updated_at=reported_at,
        reported_balance_source=None,
        estimated_balance=None,
        estimated_balance_updated_at=None,
        balance_freshness_status=None,
        balance_status=None,
        low_balance_threshold=low_threshold,
        critical_balance_threshold=critical_threshold,
        auto_disable_on_exhausted=False,
        is_active=True,
    )


def test_long_task_allows_expired_balance_when_cost_is_covered():
    channel = _channel(reported_balance=100.0, reported_age=timedelta(days=4))

    allowed, reason = evaluate_channel_balance_guard(
        channel,
        estimated_cost=10.0,
        long_task=True,
    )

    assert allowed is True
    assert reason is None
    assert channel.balance_freshness_status == "expired"


def test_long_task_allows_unknown_balance_information():
    channel = _channel(reported_balance=None)

    allowed, reason = evaluate_channel_balance_guard(
        channel,
        estimated_cost=10.0,
        long_task=True,
    )

    assert allowed is True
    assert reason is None
    assert channel.balance_freshness_status == "unknown"


def test_long_task_allows_low_balance_when_cost_is_covered():
    channel = _channel(reported_balance=10.0, reported_age=timedelta(minutes=5))

    allowed, reason = evaluate_channel_balance_guard(
        channel,
        estimated_cost=1.0,
        long_task=True,
    )

    assert allowed is True
    assert reason is None
    assert channel.balance_status == "low"


def test_long_task_blocks_exhausted_balance():
    channel = _channel(reported_balance=0.0, reported_age=timedelta(minutes=5))

    allowed, reason = evaluate_channel_balance_guard(channel, long_task=True)

    assert allowed is False
    assert reason == "渠道余额已耗尽"


def test_long_task_blocks_when_estimated_cost_exceeds_balance():
    channel = _channel(reported_balance=5.0, reported_age=timedelta(minutes=5))

    allowed, reason = evaluate_channel_balance_guard(
        channel,
        estimated_cost=6.0,
        long_task=True,
    )

    assert allowed is False
    assert "渠道估算余额不足" in reason


def test_self_hosted_channel_is_not_applicable_and_never_blocks_routing():
    channel = _channel(
        reported_balance=0.0,
        account_type="self_hosted",
        monitoring_mode="disabled",
    )

    allowed, reason = evaluate_channel_balance_guard(channel, estimated_cost=999.0)

    assert allowed is True
    assert reason is None
    assert channel.balance_status == "not_applicable"
    assert channel.balance_freshness_status == "not_applicable"
    assert channel.estimated_balance is None


def test_credit_balance_does_not_compare_cny_request_cost():
    channel = _channel(
        reported_balance=5.0,
        balance_unit="积分",
        monitoring_mode="manual",
    )

    allowed, reason = evaluate_channel_balance_guard(channel, estimated_cost=6.0)

    assert allowed is True
    assert reason is None
    assert channel.balance_status == "low"


def test_manual_balance_monitoring_blocks_exhausted_channel_without_legacy_switches():
    channel = _channel(reported_balance=0.0, reported_age=timedelta(minutes=5))
    channel.balance_check_enabled = False
    channel.auto_disable_on_exhausted = False

    allowed, reason = evaluate_channel_balance_guard(channel, long_task=True)

    assert allowed is False
    assert reason == "渠道余额已耗尽"
    # 只跳过当前路由候选，不把渠道永久设为停用；余额同步恢复后可自动重新参与路由。
    assert channel.is_active is True
