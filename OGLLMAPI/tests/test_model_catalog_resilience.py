import json
from types import SimpleNamespace

import pytest
from fastapi.encoders import jsonable_encoder

from app.api.admin.channels import model_marketplace
from app.api.admin.published_models import _model_to_dict, list_model_providers
from app.core.router import ChannelRouter
from app.models.channel import Channel, ChannelModel
from app.models.published_model import ModelProvider, PublishedModel


class _ScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _ExecuteResult:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return _ScalarResult(self._rows)

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _FakeDb:
    def __init__(self, rows):
        self._rows = rows

    async def execute(self, _statement):
        return _ExecuteResult(self._rows)


def _published_model_with_orphaned_provider():
    channel = Channel(
        id="channel-ok",
        name="Healthy Channel",
        provider="openai",
        base_url="https://example.test/v1",
        api_key="test-key",
        is_active=True,
        status="active",
        priority=10,
        weight=2,
    )
    channel_model = ChannelModel(
        id="sku-ok",
        channel_id=channel.id,
        model_name="public-model",
        upstream_model="upstream-model",
        is_active=True,
        input_price=1.0,
        output_price=2.0,
        price_source="manual",
    )
    channel.models = [channel_model]

    published = PublishedModel(
        id="published-1",
        model_id="public-model",
        display_name="Public Model",
        category="chat",
        is_published=True,
        input_price=3.0,
        output_price=4.0,
        sale_input=5.0,
        sale_output=6.0,
        pricing_mode="token",
    )
    orphaned = ModelProvider(
        id="provider-missing",
        published_model_id=published.id,
        channel_id="deleted-channel",
        upstream_model="missing-upstream",
        priority=0,
        is_active=True,
    )
    healthy = ModelProvider(
        id="provider-ok",
        published_model_id=published.id,
        channel_id=channel.id,
        channel_model_id=channel_model.id,
        upstream_model=channel_model.upstream_model,
        priority=1,
        is_active=True,
    )
    healthy.channel = channel
    healthy.channel_model = channel_model
    orphaned.published_model = published
    healthy.published_model = published
    published.providers = [orphaned, healthy]
    return published


def _published_model_with_nonfinite_prices():
    published = _published_model_with_orphaned_provider()
    channel_model = published.providers[1].channel_model
    channel_model.input_price = float("nan")
    channel_model.output_price = float("inf")
    channel_model.cache_creation_price = float("-inf")
    channel_model.cache_read_price = float("nan")
    channel_model.price_per_request = float("inf")
    channel_model.price_per_second = float("nan")
    published.input_price = float("nan")
    published.output_price = float("inf")
    published.price_per_request = float("nan")
    published.cost_input = float("-inf")
    published.sale_input = float("nan")
    published.sale_output = float("inf")
    published.sale_per_request = float("nan")
    published.markup_ratio = float("inf")
    return published


def _assert_strict_json_safe(payload):
    json.dumps(jsonable_encoder(payload), allow_nan=False)


def test_safe_json_response_sanitizes_nonfinite_numbers():
    from app.main import SafeJSONResponse

    response = SafeJSONResponse({"bad": float("nan"), "nested": [float("inf"), 1]})

    assert json.loads(response.body) == {"bad": None, "nested": [None, 1]}


def test_published_model_serializer_keeps_working_with_orphaned_provider():
    payload = _model_to_dict(_published_model_with_orphaned_provider())

    assert payload["provider_count"] == 1
    assert payload["available_count"] == 1
    assert payload["providers"] == ["openai"]
    assert any(row["channel_status"] == "missing" for row in payload["provider_channels"])


def test_published_model_serializer_sanitizes_nonfinite_prices():
    payload = _model_to_dict(_published_model_with_nonfinite_prices())

    _assert_strict_json_safe(payload)
    assert payload["sale_input"] is None
    assert payload["sale_output"] is None
    assert payload["effective_sale_input"] is None
    healthy_channel = next(row for row in payload["provider_channels"] if row["id"] == "provider-ok")
    assert healthy_channel["input_price"] == 0.0
    assert healthy_channel["output_price"] == 0.0


@pytest.mark.asyncio
async def test_marketplace_skips_orphaned_provider_and_uses_healthy_binding():
    published = _published_model_with_orphaned_provider()

    items = await model_marketplace(db=_FakeDb([published]), user=SimpleNamespace())

    assert len(items) == 1
    assert items[0]["model_name"] == "public-model"
    assert items[0]["provider"] == "openai"
    assert items[0]["status"] == "available"


@pytest.mark.asyncio
async def test_marketplace_sanitizes_nonfinite_prices():
    published = _published_model_with_nonfinite_prices()

    items = await model_marketplace(db=_FakeDb([published]), user=SimpleNamespace())

    _assert_strict_json_safe(items)
    assert items[0]["input_price_cny"] == 0.0
    assert items[0]["output_price_cny"] == 0.0


@pytest.mark.asyncio
async def test_available_models_skips_orphaned_provider():
    published = _published_model_with_orphaned_provider()

    items = await ChannelRouter.get_available_models(_FakeDb([published]))

    assert [item["id"] for item in items] == ["public-model"]
    assert items[0]["owned_by"] == "openai"
    assert items[0]["channel_count"] == 1


@pytest.mark.asyncio
async def test_available_models_sanitizes_nonfinite_prices():
    published = _published_model_with_nonfinite_prices()

    items = await ChannelRouter.get_available_models(_FakeDb([published]))

    _assert_strict_json_safe(items)
    assert items[0]["pricing"]["input"] == 0.0
    assert items[0]["pricing"]["output"] == 0.0


@pytest.mark.asyncio
async def test_public_pricing_sanitizes_nonfinite_prices():
    from app import main as app_main

    row = {
        "id": "published-1",
        "model_id": "public-model",
        "display_name": "Public Model",
        "category": "chat",
        "is_hot": False,
        "input_price": float("nan"),
        "output_price": float("inf"),
        "sale_input": float("nan"),
        "sale_output": float("inf"),
        "limited_sale_enabled": False,
        "limited_sale_starts_at": None,
        "limited_sale_ends_at": None,
        "limited_sale_input": float("-inf"),
        "limited_sale_output": float("nan"),
        "context_length": None,
    }

    payload = {
        "success": True,
        "data": [
            app_main._serialize_public_pricing_row(
                row,
                {"providers": {"openai"}, "channel_count": 1},
            )
        ],
    }

    _assert_strict_json_safe(payload)
    assert payload["success"] is True
    assert payload["data"][0]["input_price"] == 0.0
    assert payload["data"][0]["output_price"] == 0.0
    assert payload["data"][0]["context_length"] == 8000
    assert payload["data"][0]["providers"] == ["openai"]


@pytest.mark.asyncio
async def test_provider_list_marks_orphaned_binding_without_crashing():
    published = _published_model_with_orphaned_provider()

    providers = await list_model_providers(
        "public-model",
        db=_FakeDb([published]),
        _=SimpleNamespace(),
    )

    assert providers[0]["channel_status"] == "missing"
    assert providers[0]["is_active"] is False
    assert providers[1]["channel_status"] == "active"
