"""发布模型同层渠道路由权重的单元测试。

只覆盖纯函数：权重回退、加权在途负载、同层排序。
渠道下线/排除等选择逻辑由已有集成测试覆盖。
"""

import random

import pytest

from app.core.router import (
    _effective_route_weight,
    _order_same_tier_candidates,
    _route_load,
    _weighted_order,
)


class DummyChannel:
    def __init__(self, name: str, weight: int = 1):
        self.id = name
        self.name = name
        self.weight = weight


class DummyBinding:
    def __init__(self, weight=None):
        self.weight = weight


class DummyChannelModel:
    """ChannelModel 没有绑定权重字段，应回退渠道权重。"""


def candidate(inflight: int, channel: DummyChannel, binding=None):
    return (inflight, channel, binding if binding is not None else DummyChannelModel())


def test_binding_weight_overrides_channel_weight():
    channel = DummyChannel("a", weight=70)
    assert _effective_route_weight(DummyBinding(weight=30), channel) == 30
    assert _effective_route_weight(DummyBinding(weight=None), channel) == 70
    assert _effective_route_weight(DummyBinding(weight=0), channel) == 70
    assert _effective_route_weight(DummyChannelModel(), channel) == 70
    assert _effective_route_weight(DummyBinding(weight=None), DummyChannel("b", weight=0)) == 1


def test_route_load_is_inflight_divided_by_weight():
    channel = DummyChannel("a", weight=1)
    assert _route_load(candidate(4, channel, DummyBinding(weight=2))) == 2
    assert _route_load(candidate(0, channel, DummyBinding(weight=70))) == 0


def test_weighted_order_follows_binding_weights():
    channel_a = DummyChannel("a", weight=1)
    channel_b = DummyChannel("b", weight=1)
    binding_a = DummyBinding(weight=70)
    binding_b = DummyBinding(weight=30)
    candidates = [candidate(0, channel_a, binding_a), candidate(0, channel_b, binding_b)]

    random.seed(20261029)
    picks = sum(
        1 for _ in range(4000)
        if _weighted_order(candidates)[0][1].name == "a"
    )
    ratio = picks / 4000
    assert 0.66 < ratio < 0.74


def test_weighted_load_gives_high_weight_channel_more_inflight():
    channel_a = DummyChannel("a")
    channel_b = DummyChannel("b")
    binding_a = DummyBinding(weight=70)
    binding_b = DummyBinding(weight=30)

    # 2:1 在途时，A 的加权负载（2/70）仍低于 B（1/30），应继续优先 A。
    ordered = _order_same_tier_candidates([
        candidate(2, channel_a, binding_a),
        candidate(1, channel_b, binding_b),
    ])
    assert ordered[0][1].name == "a"

    # 3:1 在途时，B 的加权负载更低，应切到 B（长期比例约 2.33:1）。
    ordered = _order_same_tier_candidates([
        candidate(3, channel_a, binding_a),
        candidate(1, channel_b, binding_b),
    ])
    assert ordered[0][1].name == "b"


def test_equal_weights_preserve_original_least_inflight_behavior():
    channel_a = DummyChannel("a", weight=1)
    channel_b = DummyChannel("b", weight=1)
    ordered = _order_same_tier_candidates([
        candidate(1, channel_a, DummyBinding(weight=1)),
        candidate(0, channel_b, DummyBinding(weight=1)),
    ])
    assert ordered[0][1].name == "b"


def test_binding_weight_normalization_and_fallback():
    from fastapi import HTTPException

    from app.api.admin.published_models import (
        _binding_weight_value,
        _normalize_binding_weight,
    )

    assert _normalize_binding_weight(None) is None
    assert _normalize_binding_weight("") is None
    assert _normalize_binding_weight(70) == 70
    assert _normalize_binding_weight("30") == 30
    for invalid in (0, -1, 1001, "abc"):
        with pytest.raises(HTTPException):
            _normalize_binding_weight(invalid)

    channel = DummyChannel("a", weight=70)
    assert _binding_weight_value(DummyBinding(weight=30), channel) == 30
    assert _binding_weight_value(DummyBinding(weight=None), channel) == 70
    assert _binding_weight_value(DummyBinding(weight=0), channel) == 70
