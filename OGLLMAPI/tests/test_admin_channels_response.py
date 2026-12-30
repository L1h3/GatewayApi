import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi.encoders import jsonable_encoder
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.admin.channels import _channel_identity_key, _serialize_channel_response, create_channel, list_channels, update_channel
from app.config import now_shanghai
from app.schemas.schemas import ChannelCreate, ChannelResponse, ChannelUpdate


def _assert_strict_json_safe(payload):
    json.dumps(jsonable_encoder(payload), allow_nan=False)


def _legacy_channel():
    created_at = now_shanghai() - timedelta(days=1)
    model = SimpleNamespace(
        id="model-1",
        channel_id="channel-1",
        model_name=None,
        upstream_model="gpt-test",
        public_model_key="",
        input_price=None,
        output_price="not-a-number",
        cache_creation_price=None,
        cache_read_price=float("nan"),
        pricing_mode=None,
        price_per_request="1.25",
        price_per_second=None,
        fallback_priority=None,
        is_active=None,
        price_source="",
        endpoint_type=None,
        protocol_profile=None,
        test_payload="legacy-bad-json",
        fixed_parameters=["bad"],
        allowed_parameters=None,
        availability_tracking=None,
        availability_status=None,
        last_seen_at="legacy-date",
        missing_since=None,
        missing_sync_count="bad-count",
        availability_reason="",
    )
    return SimpleNamespace(
        id="channel-1",
        name="Legacy DMX",
        provider="custom",
        base_url="https://www.dmxapi.cn/v1",
        api_key="secret",
        extra_config={"dmx_system_token": "system-token", "dmx_user_id": "42"},
        priority=None,
        weight=None,
        is_active=None,
        status=None,
        consecutive_failures=None,
        max_failures=None,
        rate_limit=None,
        daily_limit=None,
        balance="12.3",
        balance_account_type="third_party",
        balance_monitoring_mode="manual",
        balance_unit=None,
        balance_sync_interval_seconds=None,
        balance_last_sync_attempt_at=None,
        balance_sync_error=None,
        balance_breakdown={"metered": "4.5", "test": "bad", 7: 2, "flag": True},
        reported_balance=None,
        reported_balance_currency=None,
        reported_balance_updated_at=None,
        reported_balance_source=None,
        estimated_balance=None,
        estimated_balance_updated_at=None,
        balance_freshness_status=None,
        balance_status=None,
        low_balance_threshold=None,
        critical_balance_threshold="bad",
        balance_check_enabled=False,
        auto_disable_on_exhausted=True,
        description=None,
        group=None,
        tags="legacy-bad-tags",
        max_concurrency=None,
        timeout_seconds=None,
        error_rate_threshold=None,
        cooldown_seconds=None,
        model_catalog_enabled=None,
        auto_sync_enabled=None,
        sync_interval_seconds=None,
        last_synced_at="legacy-date",
        sync_status=None,
        sync_remove_stale=None,
        pricing_sync_enabled=None,
        last_pricing_synced_at=None,
        pricing_sync_status=None,
        created_at=created_at,
        models=[model],
    )


def test_channel_response_serializer_sanitizes_legacy_values_without_mutating_source():
    channel = _legacy_channel()

    payload = _serialize_channel_response(
        channel,
        today_cost="1.2345678",
        seven_day_cost="bad",
    )
    response = ChannelResponse.model_validate(payload)
    _assert_strict_json_safe(payload)

    assert response.today_cost == pytest.approx(1.234568)
    assert response.seven_day_cost == 0.0
    assert response.balance == pytest.approx(12.3)
    assert response.reported_balance == pytest.approx(12.3)
    assert response.balance_breakdown == {"metered": 4.5, "7": 2.0}
    assert response.balance_api_sync_supported is True
    assert response.dmx_balance_credentials_configured is True
    assert response.tags is None
    assert response.models[0].model_name == "gpt-test"
    assert response.models[0].pricing_mode == "request"
    assert response.models[0].input_price == 0.0
    assert response.models[0].output_price == 0.0
    assert response.models[0].cache_read_price == 0.0
    assert response.models[0].test_payload is None
    assert response.models[0].fixed_parameters is None
    assert response.models[0].missing_sync_count == 0
    assert channel.reported_balance is None
    assert not hasattr(channel, "today_cost")


@pytest_asyncio.fixture
async def sqlite_db():
    from app.database import Base
    import app.models.api_key  # noqa: F401
    from app.models.channel import Channel  # noqa: F401
    import app.models.channel_cost  # noqa: F401
    import app.models.organization  # noqa: F401
    import app.models.published_model  # noqa: F401
    import app.models.task  # noqa: F401
    import app.models.task_error_log  # noqa: F401
    import app.models.usage  # noqa: F401
    import app.models.user  # noqa: F401

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()


def test_channel_identity_key_normalizes_base_url_slashes():
    assert _channel_identity_key(" DMXAPI ", "https://www.dmxapi.cn/v1/") == (
        "dmxapi",
        "https://www.dmxapi.cn/v1",
    )


@pytest.mark.asyncio
async def test_create_channel_rejects_duplicate_name_and_base_url(sqlite_db):
    from app.models.channel import Channel

    sqlite_db.add(Channel(
        id="channel-existing",
        name="DMXAPI",
        provider="openai",
        base_url="https://www.dmxapi.cn/v1",
        api_key="secret",
    ))
    await sqlite_db.flush()

    with pytest.raises(HTTPException) as exc:
        await create_channel(
            ChannelCreate(
                name=" dmxapi ",
                provider="openai",
                base_url="https://www.dmxapi.cn/v1/",
                api_key="new-secret",
            ),
            sqlite_db,
            SimpleNamespace(),
        )

    assert exc.value.status_code == 409
    assert "相同名称和 API 地址" in exc.value.detail


@pytest.mark.asyncio
async def test_update_channel_rejects_duplicate_name_and_base_url(sqlite_db):
    from app.models.channel import Channel

    sqlite_db.add_all([
        Channel(
            id="channel-existing",
            name="DMXAPI",
            provider="openai",
            base_url="https://www.dmxapi.cn/v1",
            api_key="secret",
        ),
        Channel(
            id="channel-other",
            name="Other",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="secret",
        ),
    ])
    await sqlite_db.flush()

    with pytest.raises(HTTPException) as exc:
        await update_channel(
            "channel-other",
            ChannelUpdate(name="dmxapi", base_url="https://www.dmxapi.cn/v1/"),
            sqlite_db,
            SimpleNamespace(),
        )

    assert exc.value.status_code == 409


class _ScalarResult:
    def __init__(self, items):
        self.items = items

    def scalars(self):
        return self

    def all(self):
        return self.items


class _RowsResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class _ReadOnlyFakeDb:
    def __init__(self, channel, *, today_cost=2.5, seven_day_cost=8.75):
        self.channel = channel
        self.today_cost = today_cost
        self.seven_day_cost = seven_day_cost
        self.execute_count = 0

    async def execute(self, _statement):
        self.execute_count += 1
        if self.execute_count == 1:
            return _ScalarResult([self.channel])
        if self.execute_count == 2:
            return _RowsResult([(self.channel.id, self.today_cost)])
        if self.execute_count == 3:
            return _RowsResult([(self.channel.id, self.seven_day_cost)])
        raise AssertionError("unexpected database query")

    async def flush(self):
        raise AssertionError("channel list should not flush during a read")


@pytest.mark.asyncio
async def test_list_channels_serializes_clean_response_without_flushing():
    channel = _legacy_channel()
    db = _ReadOnlyFakeDb(channel)

    payload = await list_channels(group=None, db=db, _=SimpleNamespace())

    assert db.execute_count == 3
    assert payload[0]["today_cost"] == 2.5
    assert payload[0]["seven_day_cost"] == 8.75
    ChannelResponse.model_validate(payload[0])
    _assert_strict_json_safe(payload)
    assert channel.reported_balance is None


@pytest.mark.asyncio
async def test_list_channels_sanitizes_nonfinite_cost_rows():
    channel = _legacy_channel()
    db = _ReadOnlyFakeDb(channel, today_cost=float("nan"), seven_day_cost=float("inf"))

    payload = await list_channels(group=None, db=db, _=SimpleNamespace())

    assert payload[0]["today_cost"] == 0.0
    assert payload[0]["seven_day_cost"] == 0.0
    ChannelResponse.model_validate(payload[0])
    _assert_strict_json_safe(payload)
