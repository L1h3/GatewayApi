"""OGLLMAPI 全功能测试套件

覆盖所有新增功能的单元测试与集成测试。
使用 pytest + 内存 SQLite 数据库，无需外部依赖。

运行: pytest tests/test_all_features.py -v
"""

import asyncio
import json
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy import select

# ============================================================
# Fixtures — 内存 DB + 测试用模型数据
# ============================================================

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db():
    """创建内存 SQLite 测试数据库"""
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.database import Base

    # 导入所有模型以确保表被创建
    import app.models.user
    import app.models.organization
    import app.models.api_key
    import app.models.channel
    import app.models.usage
    import app.models.payment
    import app.models.config
    import app.models.subscription
    import app.models.task
    import app.models.published_model
    import app.models.balance_adjustment
    import app.models.playground
    import app.models.feedback
    import app.models.feedback_message
    import app.models.system_notice

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()


@pytest_asyncio.fixture
async def seed_data(db):
    """创建测试种子数据"""
    from app.models.user import User
    from app.models.organization import Organization
    from app.models.api_key import ApiKey
    from app.models.channel import Channel, ChannelModel, ModelAlias
    from app.models.subscription import SubscriptionPlan

    # 组织
    org = Organization(id="org-1", name="Test Org", type="internal", balance=100.0, quota=-1, rate_limit=300)
    db.add(org)

    # 用户
    from app.core.auth import hash_password
    admin = User(id="user-admin", username="admin", email="admin@example.com",
                 hashed_password=hash_password("pass123"),
                 role="super_admin", group="unlimited")
    user = User(id="user-1", username="testuser", email="testuser@example.com",
                hashed_password=hash_password("pass123"),
                role="user", org_id="org-1", group="basic")
    db.add_all([admin, user])

    # API Key
    key = ApiKey(id="key-1", name="test-key", key="sk-og-testkey123", user_id="user-1",
                 org_id="org-1", rate_limit=60, quota=-1)
    db.add(key)

    # 渠道
    ch = Channel(id="ch-1", name="Test OpenAI", provider="openai",
                 base_url="https://api.openai.com/v1", api_key="sk-test",
                 priority=10, max_concurrency=100, timeout_seconds=30)
    ch2 = Channel(id="ch-2", name="Test Backup", provider="openai",
                  base_url="https://backup.openai.com/v1", api_key="sk-backup",
                  priority=5, status="active")
    db.add_all([ch, ch2])

    cm1 = ChannelModel(id="cm-1", channel_id="ch-1", model_name="gpt-4o",
                       upstream_model="gpt-4o", input_price=2.5, output_price=10.0, fallback_priority=0)
    cm2 = ChannelModel(id="cm-2", channel_id="ch-2", model_name="gpt-4o",
                       upstream_model="gpt-4o", input_price=2.5, output_price=10.0, fallback_priority=1)
    cm3 = ChannelModel(id="cm-3", channel_id="ch-1", model_name="gpt-3.5-turbo",
                       upstream_model="gpt-3.5-turbo", input_price=0.5, output_price=1.5)
    db.add_all([cm1, cm2, cm3])

    # 模型别名
    alias = ModelAlias(id="alias-1", alias="gpt4", target_model="gpt-4o")
    db.add(alias)

    # 订阅计划
    plan = SubscriptionPlan(
        id="plan-basic", name="基础版", price=29.9,
        billing_cycle="monthly", cycle_days=30,
        quota_tokens=1000000, quota_requests=1000, quota_amount=50.0,
        user_group="basic", rate_limit=60,
    )
    plan_pro = SubscriptionPlan(
        id="plan-pro", name="专业版", price=99.0,
        billing_cycle="monthly", cycle_days=30,
        quota_tokens=10000000, quota_requests=10000, quota_amount=500.0,
        user_group="pro", rate_limit=300,
    )
    db.add_all([plan, plan_pro])

    await db.flush()
    return {"org": org, "admin": admin, "user": user, "key": key,
            "channel": ch, "channel_backup": ch2, "plan": plan, "plan_pro": plan_pro}


class TestRoleScopedNotifications:
    @pytest.mark.asyncio
    async def test_org_admin_balance_notification_uses_alert_center_threshold_and_switch(self, db, seed_data):
        from app.api.auth import get_notifications
        from app.models.config import SystemConfig
        from app.models.user import User

        org = seed_data["org"]
        org.balance = 25.0
        org_admin = User(
            id="org-admin-low-balance",
            username="orgadmin_low_balance",
            email="orgadmin-low-balance@example.com",
            hashed_password="x",
            role="org_admin",
            org_id=org.id,
            balance=100.0,
        )
        org_admin.organization = org
        db.add_all([
            org_admin,
            SystemConfig(key="alert_low_balance_enabled", value="true", description="test"),
            SystemConfig(key="alert_low_balance", value="30", description="test"),
        ])
        await db.flush()

        notifications = await get_notifications(db=db, user=org_admin)
        balance_notice = next((item for item in notifications if item["title"] == "组织余额不足"), None)

        assert balance_notice is not None
        assert "¥25.00" in balance_notice["message"]
        assert "¥30.00" in balance_notice["message"]
        assert balance_notice["action_path"] == "/payment"

        config = await db.get(SystemConfig, "alert_low_balance_enabled")
        config.value = "false"
        await db.flush()

        notifications = await get_notifications(db=db, user=org_admin)
        assert all(item["title"] != "组织余额不足" for item in notifications)

    @pytest.mark.asyncio
    async def test_external_user_balance_notification_uses_user_threshold_and_switch(self, db):
        from app.api.auth import get_notifications
        from app.models.config import SystemConfig
        from app.models.user import User

        user = User(
            id="external-low-balance",
            username="external_low_balance",
            email="external-low-balance@example.com",
            hashed_password="x",
            role="user",
            balance=8.0,
        )
        db.add_all([
            user,
            SystemConfig(key="alert_user_low_balance_enabled", value="true", description="test"),
            SystemConfig(key="alert_user_low_balance", value="20", description="test"),
        ])
        await db.flush()

        notifications = await get_notifications(db=db, user=user)
        balance_notice = next((item for item in notifications if item["title"] == "个人余额不足"), None)

        assert balance_notice is not None
        assert "¥8.00" in balance_notice["message"]
        assert "¥20.00" in balance_notice["message"]
        assert balance_notice["action_path"] == "/payment"

        config = await db.get(SystemConfig, "alert_user_low_balance_enabled")
        config.value = "false"
        await db.flush()

        notifications = await get_notifications(db=db, user=user)
        assert all(item["title"] != "个人余额不足" for item in notifications)


class TestApiKeyUsageStats:
    def test_actual_channel_name_only_attaches_to_super_admin_api_key_response(self, seed_data):
        from app.core.channel_visibility import attach_actual_channel_name

        admin_key = SimpleNamespace(user=seed_data["admin"])
        user_key = SimpleNamespace(user=seed_data["user"])
        response_payload = {"model": "viduq3-pro", "status": "running"}

        admin_response = attach_actual_channel_name(
            response_payload,
            api_key=admin_key,
            channel=seed_data["channel"],
        )
        user_response = attach_actual_channel_name(
            response_payload,
            api_key=user_key,
            channel=seed_data["channel"],
        )

        assert admin_response["actual_channel_name"] == "Test OpenAI"
        assert "actual_channel_name" not in user_response
        assert "actual_channel_name" not in response_payload

    def test_media_generation_handlers_use_channel_visibility_policy(self):
        from app.api.v1 import images, responses

        assert images.attach_actual_channel_name is responses.attach_actual_channel_name

    def test_usage_response_exposes_billing_unit_fields(self):
        from app.schemas.schemas import UsageResponse

        assert {
            "billing_unit",
            "pricing_mode_snapshot",
            "cache_creation_tokens",
            "cache_read_tokens",
            "billed_requests",
            "billed_seconds",
        }.issubset(UsageResponse.model_fields)

    def test_dashboard_billing_breakdown_keeps_supported_units(self):
        from app.api.admin.billing import _format_billing_breakdown

        rows = [
            ("token", 2, 1500, 0, 0, 3.5, 1.2),
            ("request", 1, 0, 2, 0, 5.0, 2.0),
            ("second", 1, 0, 1, 45, 9.0, 4.0),
        ]

        breakdown = _format_billing_breakdown(rows, include_cost=True)
        by_unit = {item["unit"]: item for item in breakdown}

        assert list(by_unit) == ["token", "request", "second"]
        assert by_unit["token"]["label"] == "按 Token"
        assert by_unit["token"]["tokens"] == 1500
        assert by_unit["request"]["billed_requests"] == 2
        assert by_unit["second"]["billed_seconds"] == 45
        assert by_unit["second"]["charge"] == 9.0
        assert by_unit["second"]["cost"] == 4.0

    def test_dashboard_billing_breakdown_hides_internal_cost_when_requested(self):
        from app.api.admin.billing import _format_billing_breakdown

        breakdown = _format_billing_breakdown(
            [("request", 1, 0, 1, 0, 5.0, 2.0)],
            include_cost=False,
        )

        assert breakdown[1]["unit"] == "request"
        assert breakdown[1]["charge"] == 5.0
        assert breakdown[1]["cost"] == 0.0

    def test_dashboard_billing_breakdown_share_never_exceeds_100(self):
        from app.api.admin.billing import _format_billing_breakdown

        breakdown = _format_billing_breakdown(
            [("token", 1, 889, 0, 0, 0.00915, 0.0)],
            include_cost=False,
        )

        assert breakdown[0]["charge"] == 0.0092
        assert breakdown[0]["share"] == 100.0

    def test_dashboard_days_window_accepts_all_time(self):
        from app.api.admin.billing import _dashboard_days_window

        since, period, day_count = _dashboard_days_window("all", default_days=7, max_days=365)

        assert since is None
        assert period == "所有时间"
        assert day_count is None

    def test_dashboard_days_window_keeps_numeric_ranges(self):
        from app.api.admin.billing import _dashboard_days_window

        since, period, day_count = _dashboard_days_window("7", default_days=30, max_days=365)

        assert since is not None
        assert period == "最近7天"
        assert day_count == 7

    @pytest.mark.asyncio
    async def test_video_task_channel_lookup_is_limited_to_super_admin(self, db, seed_data):
        from app.api.v1.responses import _task_channel_for_super_admin
        from app.models.task import AsyncTask

        task = AsyncTask(
            id="video-task-channel-visibility",
            task_type="video",
            user_id=seed_data["admin"].id,
            api_key_id=seed_data["key"].id,
            channel_id=seed_data["channel"].id,
        )
        db.add(task)
        await db.flush()

        admin_channel = await _task_channel_for_super_admin(
            db,
            api_key=SimpleNamespace(user=seed_data["admin"]),
            task=task,
        )
        user_channel = await _task_channel_for_super_admin(
            db,
            api_key=SimpleNamespace(user=seed_data["user"]),
            task=task,
        )

        assert admin_channel.name == "Test OpenAI"
        assert user_channel is None

    @pytest.mark.asyncio
    async def test_usage_list_channel_tag_is_limited_to_super_admin(self, db, seed_data):
        from app.api.admin.billing import list_usage, usage_detail
        from app.models.usage import UsageLog

        usage = UsageLog(
            id="usage-actual-channel-tag",
            request_id="req-actual-channel-tag",
            api_key_id=seed_data["key"].id,
            user_id=seed_data["user"].id,
            org_id=seed_data["org"].id,
            channel_id=seed_data["channel"].id,
            model="viduq3-pro-textTovideo-720p",
            upstream_model="viduq3-pro",
            request_type="video",
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            cost=3.125,
            charge=4.0625,
            status="success",
            latency_ms=983,
        )
        db.add(usage)
        await db.flush()

        admin_rows = await list_usage(status_filter="success", page=1, page_size=20, db=db, user=seed_data["admin"])
        admin_row = next(row for row in admin_rows if row["id"] == usage.id)
        user_rows = await list_usage(status_filter="success", page=1, page_size=20, db=db, user=seed_data["user"])
        user_row = next(row for row in user_rows if row["id"] == usage.id)
        admin_detail = await usage_detail(usage.id, db=db, user=seed_data["admin"])
        user_detail = await usage_detail(usage.id, db=db, user=seed_data["user"])

        assert admin_row["actual_channel_name"] == "Test OpenAI"
        assert admin_detail["actual_channel_name"] == "Test OpenAI"
        assert user_row["actual_channel_name"] is None
        assert user_detail["actual_channel_name"] is None

    @pytest.mark.asyncio
    async def test_key_list_used_amount_matches_usage_log_stats(self, db, seed_data):
        from app.api.admin.users import get_key_stats, list_keys
        from app.models.usage import UsageLog

        seed_data["key"].used_amount = 0.0
        db.add(UsageLog(
            id="usage-key-list-1",
            request_id="req-key-list-usage-1",
            api_key_id=seed_data["key"].id,
            user_id=seed_data["user"].id,
            org_id=seed_data["org"].id,
            channel_id=seed_data["channel"].id,
            model="wan2.6-t2v",
            upstream_model="wan2.6-t2v",
            request_type="video",
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            cost=2.0,
            charge=3.0,
            status="running",
            billed_seconds=5,
            billing_unit="request",
        ))
        await db.flush()

        keys = await list_keys(db=db, user=seed_data["admin"])
        key_row = next(row for row in keys if row.id == seed_data["key"].id)
        stats = await get_key_stats(seed_data["key"].id, db=db, user=seed_data["admin"])

        assert key_row.used_amount == 3.0
        assert stats["total_cost"] == 3.0
        assert stats["used_amount"] == 3.0

    @pytest.mark.asyncio
    async def test_key_stats_exposes_health_and_billing_units(self, db, seed_data):
        from app.api.admin.users import get_key_stats
        from app.config import now_shanghai
        from app.models.usage import UsageLog

        now = now_shanghai()
        db.add_all([
            UsageLog(
                id="usage-key-stats-token",
                request_id="req-key-stats-token",
                api_key_id=seed_data["key"].id,
                user_id=seed_data["user"].id,
                org_id=seed_data["org"].id,
                channel_id=seed_data["channel"].id,
                model="gpt-4o",
                upstream_model="gpt-4o",
                request_type="chat",
                prompt_tokens=1000,
                completion_tokens=500,
                total_tokens=1500,
                cost=1.0,
                charge=1.5,
                status="success",
                latency_ms=250,
                billing_unit="token",
                created_at=now,
            ),
            UsageLog(
                id="usage-key-stats-request",
                request_id="req-key-stats-request",
                api_key_id=seed_data["key"].id,
                user_id=seed_data["user"].id,
                org_id=seed_data["org"].id,
                channel_id=seed_data["channel"].id,
                model="dalle-image",
                upstream_model="dalle-image",
                request_type="image",
                total_tokens=777,
                cost=4.0,
                charge=6.0,
                status="success",
                latency_ms=100,
                billed_requests=3,
                billing_unit="request",
                created_at=now,
            ),
            UsageLog(
                id="usage-key-stats-second",
                request_id="req-key-stats-second",
                api_key_id=seed_data["key"].id,
                user_id=seed_data["user"].id,
                org_id=seed_data["org"].id,
                channel_id=seed_data["channel"].id,
                model="video-gen",
                upstream_model="video-gen",
                request_type="video",
                cost=1.5,
                charge=2.25,
                status="error",
                billed_seconds=45,
                billing_unit="second",
                created_at=now,
            ),
        ])
        await db.flush()

        stats = await get_key_stats(seed_data["key"].id, db=db, user=seed_data["admin"])
        by_unit = {item["unit"]: item for item in stats["month_billing_breakdown"]}

        assert stats["month_requests"] == 3
        assert stats["month_failed_requests"] == 1
        assert stats["month_success_rate"] == 66.7
        assert stats["month_avg_latency_ms"] == 175
        assert stats["month_cost"] == 9.75
        assert by_unit["token"]["tokens"] == 1500
        assert by_unit["request"]["tokens"] == 0
        assert by_unit["request"]["billed_requests"] == 3
        assert by_unit["second"]["billed_seconds"] == 45
        assert by_unit["second"]["charge"] == 2.25

    @pytest.mark.asyncio
    async def test_regular_user_cannot_override_key_policy(self, monkeypatch, db, seed_data):
        from fastapi import HTTPException
        from app.api.admin.users import create_key, update_key_settings
        from app.core.auth import hash_password
        from app.models.api_key import ApiKey
        from app.models.user import User
        from app.schemas.schemas import ApiKeyCreate, ApiKeySettingsUpdate

        monkeypatch.setattr("app.core.billing.get_default_rpm", AsyncMock(return_value=20))
        monkeypatch.setattr("app.core.billing.get_default_quota", AsyncMock(return_value=-1.0))

        independent_user = User(
            id="independent-key-user",
            username="independent_key_user",
            email="independent-key-user@example.com",
            hashed_password=hash_password("Pass1234"),
            role="user",
            balance=10.0,
        )
        db.add(independent_user)
        await db.flush()

        created = await create_key(
            ApiKeyCreate(name="self-created", rate_limit=9999, quota=999.0),
            db=db,
            user=independent_user,
        )
        assert created.rate_limit == 20
        assert created.quota == -1.0

        owned_key = ApiKey(
            id="independent-owned-key",
            name="owned",
            key="sk-og-independent-owned",
            user_id=independent_user.id,
            rate_limit=20,
            quota=-1,
        )
        db.add(owned_key)
        await db.flush()

        with pytest.raises(HTTPException) as exc:
            await update_key_settings(
                owned_key.id,
                ApiKeySettingsUpdate(rate_limit=500, quota=500.0),
                db=db,
                user=independent_user,
            )
        assert exc.value.status_code == 403
        assert owned_key.rate_limit == 20
        assert owned_key.quota == -1

    @pytest.mark.asyncio
    async def test_admin_can_update_key_policy(self, db, seed_data):
        from app.api.admin.users import update_key_settings
        from app.schemas.schemas import ApiKeySettingsUpdate

        response = await update_key_settings(
            seed_data["key"].id,
            ApiKeySettingsUpdate(rate_limit=120, quota=88.0),
            db=db,
            user=seed_data["admin"],
        )

        assert response["rate_limit"] == 120
        assert response["quota"] == 88.0
        assert seed_data["key"].rate_limit == 120
        assert seed_data["key"].quota == 88.0


class TestViduNativeMediaProvider:
    def test_model_provider_protocol_profile_prefers_bound_channel_sku(self):
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import ModelProvider, PublishedModel

        channel = Channel(
            id="bound-sku-channel",
            name="DMXAPI",
            provider="openai",
            base_url="https://www.dmxapi.cn/v1",
            api_key="dmx-key",
        )
        channel_model = ChannelModel(
            id="bound-sku",
            channel=channel,
            model_name="viduq3-pro-textTovideo-720p",
            upstream_model="viduq3-pro",
            endpoint_type="responses",
            protocol_profile="dmx_vidu_text2video",
        )
        published = PublishedModel(
            id="bound-sku-published",
            model_id="viduq3-pro-textTovideo-720p",
            category="video",
            is_published=True,
        )
        binding = ModelProvider(
            id="bound-sku-binding",
            published_model=published,
            channel=channel,
            upstream_model="viduq3-pro",
            channel_model_id=channel_model.id,
            endpoint_type="responses",
            protocol_profile="responses_media",
        )

        assert binding.protocol_profile_resolved == "dmx_vidu_text2video"
        assert binding.endpoint_type_resolved == "responses"

    @pytest.mark.asyncio
    async def test_vidu_text2video_uses_token_auth_and_native_path(self):
        from app.providers.vidu_provider import ViduProvider

        calls = []

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {"task_id": "vidu-task-1"}

        class FakeClient:
            async def post(self, url, **kwargs):
                calls.append((url, kwargs))
                return FakeResponse()

        provider = ViduProvider(
            SimpleNamespace(base_url="https://api.vidu.cn", api_key="vidu-key", timeout_seconds=30),
            SimpleNamespace(upstream_model="viduq3-pro", protocol_profile="vidu_text2video"),
        )
        provider._get_client = AsyncMock(return_value=FakeClient())

        result = await provider.submit_media_task({
            "input": [{"type": "text", "text": "a dog drinking by a river"}],
            "parameters": {"duration": 5, "size": "1280*720", "watermark": True, "provider_option": 100},
        })

        assert result["upstream_task_id"] == "vidu-task-1"
        assert calls[0][0] == "https://api.vidu.cn/ent/v2/text2video"
        assert calls[0][1]["headers"]["Authorization"] == "Token vidu-key"
        assert calls[0][1]["json"] == {
            "model": "viduq3-pro",
            "prompt": "a dog drinking by a river",
            "duration": 5,
            "aspect_ratio": "16:9",
            "resolution": "720p",
            "watermark": True,
            "provider_option": 100,
        }

    @pytest.mark.asyncio
    async def test_vidu_task_credit_insufficient_has_actionable_error_message(self):
        from app.providers.vidu_provider import ViduProvider

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "state": "failed",
                    "err_code": "CreditInsufficient",
                    "err_msg": "",
                    "credits": 0,
                }

        class FakeClient:
            async def get(self, *_args, **_kwargs):
                return FakeResponse()

        provider = ViduProvider(
            SimpleNamespace(base_url="https://api.vidu.cn", api_key="vidu-key", timeout_seconds=30),
            SimpleNamespace(upstream_model="viduq3-pro", protocol_profile="vidu_text2video"),
        )
        provider._get_client = AsyncMock(return_value=FakeClient())

        result = await provider.query_media_task("vidu-task-credit-insufficient")

        assert result["status"] == "failed"
        assert result["error_message"] == "Vidu 渠道账户积分不足，请充值或切换其他可用渠道"

    @pytest.mark.asyncio
    async def test_vidu_video_binding_uses_native_provider_submitter(self, monkeypatch):
        from app.api.v1.responses import _submit_native_media_task

        provider = SimpleNamespace(
            submit_media_task=AsyncMock(return_value={
                "upstream_task_id": "vidu-task-2",
                "raw_response": {"task_id": "vidu-task-2"},
            })
        )
        monkeypatch.setattr("app.api.v1.responses.get_provider", lambda *_: provider)

        result = await _submit_native_media_task(
            {"input": "a dog drinking by a river"},
            SimpleNamespace(provider="vidu"),
            SimpleNamespace(protocol_profile_resolved="vidu_text2video"),
        )

        assert result == {
            "upstream_task_id": "vidu-task-2",
            "raw_response": {"task_id": "vidu-task-2"},
        }
        provider.submit_media_task.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_video_handler_queues_vidu_binding_without_submitting_upstream(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses

        channel = SimpleNamespace(
            id="vidu-channel",
            name="Vidu 原厂",
            provider="vidu",
            api_key="vidu-key",
            base_url="https://api.vidu.cn",
            timeout_seconds=30,
        )
        binding = SimpleNamespace(
            id="vidu-binding",
            upstream_model="viduq3-pro",
            protocol_profile_resolved="vidu_text2video",
        )
        native_submit = AsyncMock()
        monkeypatch.setattr(responses.ChannelRouter, "select_channel", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "_submit_native_media_task", native_submit)
        monkeypatch.setattr(responses, "release_concurrency", AsyncMock())
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, None, None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", AsyncMock())
        monkeypatch.setattr("app.core.channel_balance.evaluate_channel_balance_guard", lambda *_args, **_kwargs: (True, ""))
        monkeypatch.setattr("app.core.billing.calculate_cost", lambda *_args, **_kwargs: (0.0, {}))
        monkeypatch.setattr("app.core.billing.pre_consume", AsyncMock(return_value={"amount": 0.0}))
        monkeypatch.setattr("app.core.billing.settle_consumption", AsyncMock())
        monkeypatch.setattr(
            "app.core.billing.record_usage",
            AsyncMock(return_value=SimpleNamespace(cost=0.0, charge=0.0)),
        )
        monkeypatch.setattr(responses, "create_channel_cost_log", AsyncMock(return_value=None))
        monkeypatch.setattr(responses, "mark_model_runtime_available", AsyncMock())
        monkeypatch.setattr(responses, "mark_model_runtime_unavailable", AsyncMock())
        monkeypatch.setattr(responses, "attach_actual_channel_name", lambda payload, **_kwargs: payload)

        result = await responses._handle_video_submit(
            {
                "model": "viduq3-pro",
                "input": "a dog drinking by a river",
                "parameters": {"duration": 5, "size": "1280*720"},
            },
            seed_data["key"],
            db,
            "viduq3-pro",
            "req-vidu-native-submit",
        )

        native_submit.assert_not_awaited()
        assert result == {
            "id": result["task_id"],
            "object": "response",
            "status": "pending",
            "model": "viduq3-pro",
            "task_id": result["task_id"],
        }
        from app.models.task import AsyncTask
        stored_task = await db.get(AsyncTask, result["task_id"])
        assert stored_task.status == "pending"
        assert stored_task.upstream_task_id is None
        assert stored_task.result_data["phase"] == "queued"
        assert stored_task.result_data["provider_binding_id"] == "vidu-binding"
        assert stored_task.result_data["storage_policy"] == "external_only"

    @pytest.mark.asyncio
    async def test_video_handler_reuses_existing_task_for_same_request_id(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="vidu-channel",
            name="Vidu 原厂",
            provider="vidu",
            api_key="vidu-key",
            base_url="https://api.vidu.cn",
            timeout_seconds=30,
        )
        binding = SimpleNamespace(
            id="vidu-binding",
            upstream_model="viduq3-pro",
            protocol_profile_resolved="vidu_text2video",
        )
        pre_consume = AsyncMock(return_value={"amount": 0.0})
        monkeypatch.setattr(responses.ChannelRouter, "select_channel", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "release_concurrency", AsyncMock())
        monkeypatch.setattr("app.core.channel_balance.evaluate_channel_balance_guard", lambda *_args, **_kwargs: (True, ""))
        monkeypatch.setattr("app.core.billing.calculate_cost", lambda *_args, **_kwargs: (0.0, {}))
        monkeypatch.setattr("app.core.billing.pre_consume", pre_consume)
        monkeypatch.setattr(responses, "attach_actual_channel_name", lambda payload, **_kwargs: payload)

        body = {
            "model": "viduq3-pro",
            "input": "a dog drinking by a river",
            "parameters": {"duration": 5, "size": "1280*720"},
        }

        first = await responses._handle_video_submit(body, seed_data["key"], db, "viduq3-pro", "req-idem-video")
        second = await responses._handle_video_submit(body, seed_data["key"], db, "viduq3-pro", "req-idem-video")

        result = await db.execute(select(AsyncTask).where(AsyncTask.request_id == "req-idem-video"))
        tasks = result.scalars().all()
        assert second["task_id"] == first["task_id"]
        assert len(tasks) == 1
        pre_consume.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_response_reuses_existing_media_task_before_capacity_check(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.models.published_model import PublishedModel
        from app.models.task import AsyncTask

        model = PublishedModel(
            id="pm-idem-video",
            model_id="viduq3-pro",
            category="video",
            is_published=True,
        )
        task = AsyncTask(
            id="existing-idem-video-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="vidu-channel",
            request_id="req-idem-capacity",
            model_name="viduq3-pro",
            status="pending",
            action="viduq3-pro",
            idempotency_key=responses._media_task_idempotency_key(seed_data["key"], "req-idem-capacity"),
        )
        db.add_all([model, task])
        await db.flush()

        class FakeRequest:
            headers = {"X-Request-Id": "req-idem-capacity"}
            state = SimpleNamespace(request_id="req-idem-capacity")

            async def json(self):
                return {
                    "model": "viduq3-pro",
                    "input": "a dog drinking by a river",
                    "parameters": {"duration": 5, "size": "1280*720"},
                }

        response = SimpleNamespace(headers={})
        capacity_check = AsyncMock(return_value=(False, "当前账号运行中的媒体任务已达上限"))
        monkeypatch.setattr(responses, "check_media_rate_limit", AsyncMock(return_value=(True, "当前用户")))
        monkeypatch.setattr(responses, "check_media_task_capacity", capacity_check)
        monkeypatch.setattr(responses, "attach_actual_channel_name", lambda payload, **_kwargs: payload)

        result = await responses.create_response(FakeRequest(), response, api_key=seed_data["key"], db=db)

        assert result["task_id"] == "existing-idem-video-task"
        assert result["status"] == "pending"
        capacity_check.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_worker_submits_queued_vidu_media_task(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="vidu-channel",
            name="Vidu 原厂",
            provider="vidu",
            api_key="vidu-key",
            base_url="https://api.vidu.cn",
            timeout_seconds=30,
            consecutive_failures=0,
            status="active",
        )
        binding = SimpleNamespace(
            id="vidu-binding",
            channel_id="vidu-channel",
            model_name="viduq3-pro-textTovideo-720p",
            upstream_model="viduq3-pro",
            protocol_profile_resolved="vidu_text2video",
            pricing_mode="second",
            price_per_second=0.1,
        )
        task = AsyncTask(
            id="queued-vidu-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="vidu-channel",
            request_id="req-worker-submit",
            model_name="viduq3-pro-textTovideo-720p",
            status="pending",
            action="viduq3-pro-textTovideo-720p",
            request_body=json.dumps({
                "model": "viduq3-pro-textTovideo-720p",
                "input": "a dog drinking by a river",
                "parameters": {"duration": 5, "size": "1280*720"},
            }, ensure_ascii=False),
            result_data={
                "phase": "queued",
                "storage_policy": "external_only",
                "provider_binding_id": "vidu-binding",
                "pre_charge_amount": 0.3,
                "estimated_cost": 0.2,
                "estimated_seconds": 5,
            },
        )
        db.add(task)
        await db.flush()

        monkeypatch.setattr(responses, "_load_media_task_route", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, None, None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", AsyncMock())
        monkeypatch.setattr(responses, "_submit_native_media_task", AsyncMock(return_value={
            "upstream_task_id": "vidu-upstream-task",
            "raw_response": {"task_id": "vidu-upstream-task"},
        }))
        monkeypatch.setattr(
            "app.core.billing.record_usage",
            AsyncMock(return_value=SimpleNamespace(cost=0.2, charge=0.3)),
        )
        monkeypatch.setattr("app.core.billing.settle_consumption", AsyncMock())
        monkeypatch.setattr(responses, "create_channel_cost_log", AsyncMock(return_value=SimpleNamespace(id="cost-log-1")))
        monkeypatch.setattr(responses, "mark_model_runtime_available", AsyncMock())
        monkeypatch.setattr(responses, "mark_model_runtime_unavailable", AsyncMock())

        submitted = await responses.submit_queued_media_task(db, "queued-vidu-task")

        assert submitted is True
        assert task.status == "running"
        assert task.upstream_task_id == "vidu-upstream-task"
        assert task.started_at is not None
        assert task.channel_cost_log_id == "cost-log-1"
        assert task.result_data["phase"] == "running"
        assert task.result_data["storage_policy"] == "external_only"

    @pytest.mark.asyncio
    async def test_worker_completes_direct_dmx_responses_image_result(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="dmx-channel",
            name="DMXAPI",
            provider="dmxapi",
            api_key="dmx-key",
            base_url="https://www.dmxapi.cn/v1",
            timeout_seconds=30,
            consecutive_failures=0,
            status="active",
        )
        binding = SimpleNamespace(
            id="dmx-wan-binding",
            channel_id="dmx-channel",
            model_name="wan2.6-t2i",
            upstream_model="wan2.6-t2i",
            protocol_profile_resolved="dmx_responses_image",
            pricing_mode="request",
            price_per_request=0.2,
        )
        task = AsyncTask(
            id="queued-dmx-image-task",
            task_type="image",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="dmx-channel",
            request_id="req-dmx-image-direct",
            model_name="wan2.6-t2i",
            status="pending",
            action="wan2.6-t2i",
            request_body=json.dumps({
                "model": "wan2.6-t2i",
                "input": [{"type": "text", "text": "cat"}],
                "parameters": {"size": "1280*1280"},
            }, ensure_ascii=False),
            result_data={
                "phase": "queued",
                "storage_policy": "external_only",
                "provider_binding_id": "dmx-wan-binding",
                "pre_charge_amount": 0.2,
                "estimated_cost": 0.158,
            },
            charge=0.2,
            cost=0.158,
        )
        db.add(task)
        await db.flush()

        upstream_data = {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {"type": "image", "text": "https://cdn.example.com/wan.png"},
                    ],
                }
            ],
            "usage": {"input_tokens": 0, "output_tokens": 0},
            "request_id": "dmx-req-1",
        }
        record_usage = AsyncMock(return_value=SimpleNamespace(cost=0.158, charge=0.2))
        create_cost = AsyncMock(return_value=SimpleNamespace(id="dmx-cost-log-1"))
        monkeypatch.setattr(responses, "_load_media_task_route", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, None, None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", AsyncMock())
        monkeypatch.setattr(responses, "_submit_media_task_to_upstream", AsyncMock(return_value=(upstream_data, None)))
        monkeypatch.setattr("app.core.billing.record_usage", record_usage)
        monkeypatch.setattr("app.core.billing.settle_consumption", AsyncMock())
        monkeypatch.setattr(responses, "create_channel_cost_log", create_cost)
        monkeypatch.setattr(responses, "mark_model_runtime_available", AsyncMock())
        monkeypatch.setattr(responses, "mark_model_runtime_unavailable", AsyncMock())

        submitted = await responses.submit_queued_media_task(db, "queued-dmx-image-task")

        assert submitted is True
        assert task.status == "success"
        assert task.upstream_task_id is None
        assert task.result_url == "https://cdn.example.com/wan.png"
        assert task.started_at is not None
        assert task.completed_at is not None
        assert task.channel_cost_log_id == "dmx-cost-log-1"
        assert task.result_data["phase"] == "success"
        assert task.result_data["image_url"] == "https://cdn.example.com/wan.png"
        create_cost.assert_awaited_once()
        assert create_cost.await_args.kwargs["status"] == "confirmed"

    @pytest.mark.asyncio
    async def test_worker_marks_media_task_running_before_upstream_submit(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="submit-running-channel",
            name="Submit Running Channel",
            provider="openai",
            api_key="submit-running-key",
            base_url="https://api.example.com",
            timeout_seconds=30,
        )
        binding = SimpleNamespace(
            id="submit-running-binding",
            channel_id="submit-running-channel",
            model_name="wan2.6-t2v",
            upstream_model="wan2.6-t2v",
            pricing_mode="second",
            price_per_second=0.1,
        )
        task = AsyncTask(
            id="queued-submit-running-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="submit-running-channel",
            request_id="req-worker-submit-running",
            model_name="wan2.6-t2v",
            status="pending",
            action="wan2.6-t2v",
            request_body=json.dumps({"model": "wan2.6-t2v"}, ensure_ascii=False),
            result_data={
                "phase": "queued",
                "storage_policy": "external_only",
                "provider_binding_id": "submit-running-binding",
                "pre_charge_amount": 0.3,
            },
            charge=0.3,
        )
        db.add(task)
        await db.flush()

        observed = {}

        async def submit_upstream(*args, **kwargs):
            observed["status"] = task.status
            observed["phase"] = task.result_data.get("phase")
            observed["has_submit_lease"] = bool(task.result_data.get("submit_lease_id"))
            observed["started_at"] = task.started_at
            return ({"task_id": "upstream-running-task"}, "upstream-running-task")

        monkeypatch.setattr(responses, "_load_media_task_route", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, SimpleNamespace(), None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", AsyncMock())
        monkeypatch.setattr(responses, "_submit_media_task_to_upstream", submit_upstream)
        monkeypatch.setattr(
            "app.core.billing.record_usage",
            AsyncMock(return_value=SimpleNamespace(cost=0.2, charge=0.3)),
        )
        monkeypatch.setattr("app.core.billing.settle_consumption", AsyncMock())
        monkeypatch.setattr(responses, "create_channel_cost_log", AsyncMock(return_value=None))
        monkeypatch.setattr(responses, "mark_model_runtime_available", AsyncMock())

        submitted = await responses.submit_queued_media_task(db, "queued-submit-running-task")

        assert submitted is True
        assert observed == {
            "status": "running",
            "phase": "submitting",
            "has_submit_lease": True,
            "started_at": task.started_at,
        }
        assert task.upstream_task_id == "upstream-running-task"
        assert task.status == "running"

    @pytest.mark.asyncio
    async def test_worker_skips_media_task_with_active_submit_lease(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.config import now_shanghai
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="vidu-channel",
            name="Vidu 原厂",
            provider="vidu",
            api_key="vidu-key",
            base_url="https://api.vidu.cn",
            timeout_seconds=30,
        )
        binding = SimpleNamespace(
            id="vidu-binding",
            channel_id="vidu-channel",
            model_name="viduq3-pro-textTovideo-720p",
            upstream_model="viduq3-pro",
            protocol_profile_resolved="vidu_text2video",
            pricing_mode="second",
            price_per_second=0.1,
        )
        task = AsyncTask(
            id="queued-submit-lease-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="vidu-channel",
            request_id="req-worker-submit-lease",
            model_name="viduq3-pro-textTovideo-720p",
            status="pending",
            action="viduq3-pro-textTovideo-720p",
            request_body=json.dumps({"model": "viduq3-pro-textTovideo-720p"}, ensure_ascii=False),
            result_data={
                "phase": "submitting",
                "storage_policy": "external_only",
                "provider_binding_id": "vidu-binding",
                "submitted_to_worker_at": now_shanghai().isoformat(),
                "pre_charge_amount": 0.3,
            },
        )
        db.add(task)
        await db.flush()

        load_route = AsyncMock(return_value=(channel, binding))
        submit_upstream = AsyncMock(return_value=({"task_id": "duplicate-upstream-task"}, "duplicate-upstream-task"))
        monkeypatch.setattr(responses, "_load_media_task_route", load_route)
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, None, None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", AsyncMock())
        monkeypatch.setattr(responses, "_submit_media_task_to_upstream", submit_upstream)
        monkeypatch.setattr(
            "app.core.billing.record_usage",
            AsyncMock(return_value=SimpleNamespace(cost=0.2, charge=0.3)),
        )
        monkeypatch.setattr("app.core.billing.settle_consumption", AsyncMock())
        monkeypatch.setattr(responses, "create_channel_cost_log", AsyncMock(return_value=None))
        monkeypatch.setattr(responses, "mark_model_runtime_available", AsyncMock())

        submitted = await responses.submit_queued_media_task(db, "queued-submit-lease-task")

        assert submitted is False
        load_route.assert_not_awaited()
        submit_upstream.assert_not_awaited()
        assert task.status == "running"
        assert task.started_at is not None
        assert task.upstream_task_id is None
        assert task.result_data["phase"] == "submitting"

    @pytest.mark.asyncio
    async def test_worker_marks_queued_media_task_failed_and_refunds_when_submit_rejected(self, monkeypatch, db, seed_data):
        from fastapi import HTTPException
        from app.api.v1 import responses
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="bad-channel",
            name="Bad Channel",
            provider="openai",
            api_key="bad-key",
            base_url="https://api.example.com",
            timeout_seconds=30,
        )
        binding = SimpleNamespace(
            id="bad-binding",
            channel_id="bad-channel",
            model_name="wan2.6-t2v",
            upstream_model="wan2.6-t2v",
            pricing_mode="second",
            price_per_second=0.1,
        )
        task = AsyncTask(
            id="queued-submit-rejected-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="bad-channel",
            request_id="req-worker-submit-rejected",
            model_name="wan2.6-t2v",
            status="pending",
            action="wan2.6-t2v",
            request_body=json.dumps({"model": "wan2.6-t2v"}, ensure_ascii=False),
            result_data={
                "phase": "queued",
                "storage_policy": "external_only",
                "provider_binding_id": "bad-binding",
                "pre_charge_amount": 0.5,
            },
            charge=0.5,
        )
        db.add(task)
        await db.flush()

        release_slot = AsyncMock()
        refund = AsyncMock()
        monkeypatch.setattr(responses, "_load_media_task_route", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, SimpleNamespace(), None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", release_slot)
        monkeypatch.setattr(
            responses,
            "_submit_media_task_to_upstream",
            AsyncMock(side_effect=HTTPException(status_code=401, detail="Invalid token")),
        )
        monkeypatch.setattr("app.core.billing.refund_consumption", refund)
        monkeypatch.setattr(responses, "mark_model_runtime_unavailable", AsyncMock())

        submitted = await responses.submit_queued_media_task(db, "queued-submit-rejected-task")

        assert submitted is True
        assert task.status == "failed"
        assert task.result_data["phase"] == "failed"
        assert "Invalid token" in task.error_message
        assert task.refunded_at is not None
        assert task.refund_amount == 0.5
        refund.assert_awaited_once()
        release_slot.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_worker_marks_queued_media_task_failed_and_refunds_when_submit_times_out(self, monkeypatch, db, seed_data):
        import httpx
        from app.api.v1 import responses
        from app.models.task import AsyncTask

        channel = SimpleNamespace(
            id="slow-channel",
            name="Slow Channel",
            provider="openai",
            api_key="slow-key",
            base_url="https://api.example.com",
            timeout_seconds=30,
        )
        binding = SimpleNamespace(
            id="slow-binding",
            channel_id="slow-channel",
            model_name="wan2.6-t2v",
            upstream_model="wan2.6-t2v",
            pricing_mode="second",
            price_per_second=0.1,
        )
        task = AsyncTask(
            id="queued-submit-timeout-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="slow-channel",
            request_id="req-worker-submit-timeout",
            model_name="wan2.6-t2v",
            status="pending",
            action="wan2.6-t2v",
            request_body=json.dumps({"model": "wan2.6-t2v"}, ensure_ascii=False),
            result_data={
                "phase": "queued",
                "storage_policy": "external_only",
                "provider_binding_id": "slow-binding",
                "pre_charge_amount": 0.7,
            },
            charge=0.7,
        )
        db.add(task)
        await db.flush()

        release_slot = AsyncMock()
        refund = AsyncMock()
        mark_unavailable = AsyncMock()
        monkeypatch.setattr(responses, "_load_media_task_route", AsyncMock(return_value=(channel, binding)))
        monkeypatch.setattr(responses, "acquire_media_submit_slot", AsyncMock(return_value=(True, SimpleNamespace(), None)))
        monkeypatch.setattr(responses, "release_media_submit_slot", release_slot)
        monkeypatch.setattr(
            responses,
            "_submit_media_task_to_upstream",
            AsyncMock(side_effect=httpx.TimeoutException("submit timed out")),
        )
        monkeypatch.setattr("app.core.billing.refund_consumption", refund)
        monkeypatch.setattr(responses, "mark_model_runtime_unavailable", mark_unavailable)

        submitted = await responses.submit_queued_media_task(db, "queued-submit-timeout-task")
        submitted_again = await responses.submit_queued_media_task(db, "queued-submit-timeout-task")

        assert submitted is True
        assert submitted_again is False
        assert task.status == "failed"
        assert task.result_data["phase"] == "failed"
        assert task.result_data["submit_error_code"] == "submit_exception"
        assert "超时" in task.error_message
        assert "submit_lease_id" not in task.result_data
        assert "submitted_to_worker_at" not in task.result_data
        assert task.refunded_at is not None
        assert task.refund_amount == 0.7
        refund.assert_awaited_once()
        release_slot.assert_awaited_once()
        mark_unavailable.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_poller_submits_queued_media_tasks_before_polling_running_tasks(self, monkeypatch, db, seed_data):
        from app.api.v1 import responses
        from app.core import video_poller
        from app.models.task import AsyncTask

        task = AsyncTask(
            id="poller-queued-task",
            task_type="video",
            user_id=seed_data["key"].user_id,
            api_key_id=seed_data["key"].id,
            channel_id="vidu-channel",
            request_id="req-poller-submit",
            model_name="viduq3-pro-textTovideo-720p",
            status="pending",
            action="viduq3-pro-textTovideo-720p",
            request_body=json.dumps({"model": "viduq3-pro-textTovideo-720p"}, ensure_ascii=False),
            result_data={"phase": "queued", "storage_policy": "external_only"},
        )
        db.add(task)
        await db.flush()

        @asynccontextmanager
        async def session_override():
            yield db

        submit_queued = AsyncMock(return_value=True)
        poll_running = AsyncMock()
        monkeypatch.setattr(video_poller, "async_session", session_override)
        monkeypatch.setattr(responses, "submit_queued_media_task", submit_queued)
        monkeypatch.setattr(video_poller, "_poll_single_task_by_id", poll_running)
        monkeypatch.setattr(video_poller, "_retry_external_video_cache", AsyncMock())

        await video_poller.poll_video_tasks()

        submit_queued.assert_awaited_once_with(db, "poller-queued-task")
        poll_running.assert_not_awaited()

    def test_video_cache_policy_requires_explicit_enabled_platform_cache(self):
        from app.api.v1 import responses

        assert responses._should_cache_video_to_platform(None, {}) is False
        assert responses._should_cache_video_to_platform(
            None,
            {"metadata": {"playground_storage_policy": "browser_local"}},
        ) is False
        assert responses._should_cache_video_to_platform(
            None,
            {"metadata": {"playground_storage_policy": "platform_cache"}},
        ) is False

    @pytest.mark.asyncio
    async def test_poller_queries_vidu_task_with_original_channel_adapter(self, monkeypatch, db, seed_data):
        from app.core import video_poller
        from app.models.channel import Channel
        from app.models.published_model import ModelProvider, PublishedModel
        from app.models.task import AsyncTask

        channel = Channel(
            id="vidu-poller-channel",
            name="Vidu 原厂",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-key",
            status="active",
        )
        published = PublishedModel(
            id="vidu-poller-published",
            model_id="viduq3-pro-poller",
            category="video",
            is_published=True,
        )
        binding = ModelProvider(
            id="vidu-poller-binding",
            published_model_id=published.id,
            channel_id=channel.id,
            upstream_model="viduq3-pro",
            protocol_profile="vidu_text2video",
        )
        task = AsyncTask(
            id="vidu-poller-task",
            task_type="video",
            user_id=seed_data["user"].id,
            api_key_id=seed_data["key"].id,
            channel_id=channel.id,
            model_name=published.model_id,
            upstream_task_id="vidu-upstream-task",
            status="running",
            result_data={
                "phase": "running",
                "storage_policy": "external_only",
                "provider_binding_id": binding.id,
            },
        )
        db.add_all([channel, published, binding, task])
        await db.flush()

        provider = SimpleNamespace(
            query_media_task=AsyncMock(return_value={
                "status": "success",
                "result_url": "https://cdn.example.com/vidu-result.mp4",
                "result_data": {"state": "success"},
                "error_message": None,
            })
        )
        monkeypatch.setattr(video_poller, "get_provider", lambda *_: provider, raising=False)
        monkeypatch.setattr(video_poller, "_mark_task_success", AsyncMock())
        monkeypatch.setattr(video_poller, "mark_model_runtime_available", AsyncMock())
        monkeypatch.setattr(video_poller, "_mark_poll_failure", AsyncMock())

        class ForbiddenGenericClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, *_args, **_kwargs):
                raise AssertionError("Vidu 任务不得使用通用 /v1/responses 轮询")

        monkeypatch.setattr(video_poller.httpx, "AsyncClient", lambda *_args, **_kwargs: ForbiddenGenericClient())

        await video_poller._poll_single_task(db, task)

        provider.query_media_task.assert_awaited_once_with("vidu-upstream-task")
        assert task.status == "success"
        assert task.result_url == "https://cdn.example.com/vidu-result.mp4"
        assert task.result_data["storage_policy"] == "external_only"
        assert task.result_data["provider_binding_id"] == binding.id
        assert task.result_data["state"] == "success"


class TestKlingNativeImageProvider:
    @pytest.mark.asyncio
    async def test_native_media_adapters_reject_generic_model_list_sync(self):
        """原生媒体渠道没有通用 /v1/models，不能开启模型列表自动同步。"""
        from app.core.model_sync import supports_model_auto_sync, sync_channel_models

        assert supports_model_auto_sync("openai") is True
        assert supports_model_auto_sync("vidu") is False
        assert supports_model_auto_sync("kling") is False
        # 自建资源与模型目录是两个独立维度。即使是 OpenAI 兼容服务，
        # 未明确提供 GET /v1/models 时也只能手动维护渠道模型。
        from app.models.channel import Channel
        self_hosted_without_catalog = Channel(
            provider="openai",
            name="本地模型服务",
            base_url="http://localhost:8000/v1",
            api_key="local",
            model_catalog_enabled=False,
        )
        assert supports_model_auto_sync(self_hosted_without_catalog) is False

        with pytest.raises(ValueError, match="Vidu 原生适配器不支持通用 /v1/models"):
            await sync_channel_models(None, SimpleNamespace(provider="vidu"))

    @pytest.mark.asyncio
    async def test_kling_channel_probe_uses_non_billed_native_validation_request(self, monkeypatch):
        """供应商页测试可灵时，不得走缺少 /v1 的通用图片端点或创建图片任务。"""
        import httpx
        from app.api.admin import channels

        calls = []

        class FakeResponse:
            status_code = 400

            def json(self):
                return {"code": 1001, "message": "prompt is required"}

            def raise_for_status(self):
                request = httpx.Request("POST", "https://api-beijing.klingai.com/v1/images/generations")
                response = httpx.Response(400, request=request, json=self.json())
                raise httpx.HTTPStatusError("bad request", request=request, response=response)

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return None

            async def post(self, url, **kwargs):
                calls.append((url, kwargs))
                return FakeResponse()

        monkeypatch.setattr(channels.httpx, "AsyncClient", lambda **_kwargs: FakeClient())

        category, _ = await channels._probe_channel_model(
            SimpleNamespace(
                provider="kling",
                base_url="https://api-beijing.klingai.com",
                api_key="kling-test-key",
                timeout_seconds=30,
            ),
            SimpleNamespace(
                model_name="kling-v3",
                upstream_model="kling-v3",
                endpoint_type="images_generations",
                protocol_profile="kling_text2image",
            ),
        )

        assert category == "image"
        assert calls == [(
            "https://api-beijing.klingai.com/v1/images/generations",
            {
                "headers": {"Authorization": "Bearer kling-test-key", "Content-Type": "application/json"},
                # 缺少必填 prompt 且 n=0，只用于校验路径与鉴权，不能创建任务。
                "json": {"model_name": "kling-v3", "n": 0},
            },
        )]

    @pytest.mark.asyncio
    async def test_published_model_probe_uses_kling_native_validation_request(self):
        from app.api.admin import published_models

        calls = []

        class FakeResponse:
            status_code = 400

            def json(self):
                return {"code": 1001, "message": "prompt is required"}

            @property
            def text(self):
                return "prompt is required"

            def raise_for_status(self):
                raise AssertionError("400 validation response should be accepted as a safe Kling probe")

        class FakeClient:
            async def post(self, url, **kwargs):
                calls.append((url, kwargs))
                return FakeResponse()

        await published_models._run_channel_model_probe(
            FakeClient(),
            SimpleNamespace(
                provider="kling",
                base_url="https://api-beijing.klingai.com",
                api_key="kling-test-key",
            ),
            "kling-v3",
            "image",
            "images_generations",
            protocol_profile="kling_text2image",
        )

        assert calls == [(
            "https://api-beijing.klingai.com/v1/images/generations",
            {
                "headers": {"Authorization": "Bearer kling-test-key", "Content-Type": "application/json"},
                "json": {"model_name": "kling-v3", "n": 0},
            },
        )]

    @pytest.mark.asyncio
    async def test_pre_publish_check_prefers_kling_image_contract_over_name_guess(self, monkeypatch):
        import httpx
        from app.api.admin import published_models

        calls = []

        class FakeResponse:
            status_code = 400

            def json(self):
                return {"code": 1001, "message": "prompt is required"}

            @property
            def text(self):
                return "prompt is required"

            def raise_for_status(self):
                raise AssertionError("400 validation response should be accepted as a safe Kling probe")

        class FakeClient:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *_args):
                return False

            async def post(self, url, **kwargs):
                calls.append((url, kwargs))
                return FakeResponse()

        monkeypatch.setattr(httpx, "AsyncClient", lambda **_kwargs: FakeClient())

        result = await published_models._pre_publish_check(
            SimpleNamespace(
                provider="kling",
                base_url="https://api-beijing.klingai.com",
                api_key="kling-test-key",
            ),
            "kling-v3",
            "images_generations",
            "kling_text2image",
        )

        assert result["ok"] is True
        assert calls == [(
            "https://api-beijing.klingai.com/v1/images/generations",
            {
                "headers": {"Authorization": "Bearer kling-test-key", "Content-Type": "application/json"},
                "json": {"model_name": "kling-v3", "n": 0},
            },
        )]

    @pytest.mark.asyncio
    async def test_kling_text2image_submits_v3_2k_then_polls_result_url(self):
        from app.providers.kling_provider import KlingProvider

        calls = []

        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload

            def raise_for_status(self):
                return None

            def json(self):
                return self.payload

        class FakeClient:
            async def post(self, url, **kwargs):
                calls.append(("post", url, kwargs))
                return FakeResponse({
                    "code": 0,
                    "data": {"task_id": "kling-task-1", "task_status": "submitted"},
                })

            async def get(self, url, **kwargs):
                calls.append(("get", url, kwargs))
                return FakeResponse({
                    "code": 0,
                    "data": {
                        "task_id": "kling-task-1",
                        "task_status": "succeed",
                        "task_result": {"images": [{"url": "https://cdn.example.com/kling.png"}]},
                    },
                })

        provider = KlingProvider(
            SimpleNamespace(
                base_url="https://api-beijing.klingai.com",
                api_key="kling-test-key",
                timeout_seconds=30,
            ),
            SimpleNamespace(upstream_model="kling-v3", protocol_profile="kling_text2image"),
        )
        provider._get_client = AsyncMock(return_value=FakeClient())
        provider._sleep = AsyncMock()

        result = await provider.image_generations({
            "prompt": "一只坐在窗边的橘猫",
            "size": "1024x1024",
            "watermark": False,
        })

        assert result["data"] == [{"url": "https://cdn.example.com/kling.png"}]
        assert calls[0][0:2] == ("post", "https://api-beijing.klingai.com/v1/images/generations")
        assert calls[0][2]["headers"]["Authorization"] == "Bearer kling-test-key"
        assert calls[0][2]["json"] == {
            "model_name": "kling-v3",
            "prompt": "一只坐在窗边的橘猫",
            "n": 1,
            "resolution": "2k",
            "aspect_ratio": "1:1",
            "watermark_info": {"enabled": False},
        }
        assert calls[1][0:2] == ("get", "https://api-beijing.klingai.com/v1/images/generations/kling-task-1")

    @pytest.mark.asyncio
    async def test_kling_text2image_exposes_native_async_media_task_methods(self):
        from app.providers.kling_provider import KlingProvider

        calls = []

        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload

            def raise_for_status(self):
                return None

            def json(self):
                return self.payload

        class FakeClient:
            async def post(self, url, **kwargs):
                calls.append(("post", url, kwargs))
                return FakeResponse({
                    "code": 0,
                    "data": {"task_id": "kling-task-async", "task_status": "submitted"},
                })

            async def get(self, url, **kwargs):
                calls.append(("get", url, kwargs))
                return FakeResponse({
                    "code": 0,
                    "data": {
                        "task_id": "kling-task-async",
                        "task_status": "succeed",
                        "task_result": {"images": [{"url": "https://cdn.example.com/kling-async.png"}]},
                    },
                })

        provider = KlingProvider(
            SimpleNamespace(
                base_url="https://api-beijing.klingai.com",
                api_key="kling-test-key",
                timeout_seconds=30,
            ),
            SimpleNamespace(upstream_model="kling-v3", protocol_profile="kling_text2image"),
        )
        provider._get_client = AsyncMock(return_value=FakeClient())

        submitted = await provider.submit_media_task({
            "input": [{"type": "text", "text": "一只坐在窗边的橘猫"}],
            "parameters": {"resolution": "2k", "watermark": False},
        })
        queried = await provider.query_media_task("kling-task-async")

        assert submitted["upstream_task_id"] == "kling-task-async"
        assert queried["status"] == "success"
        assert queried["result_url"] == "https://cdn.example.com/kling-async.png"
        assert calls[0][0:2] == ("post", "https://api-beijing.klingai.com/v1/images/generations")
        assert calls[1][0:2] == ("get", "https://api-beijing.klingai.com/v1/images/generations/kling-task-async")

    def test_kling_provider_is_selected_and_image_profile_is_inferred(self):
        from app.core.model_protocols import infer_protocol_profile
        from app.providers.kling_provider import KlingProvider
        from app.providers.registry import get_provider

        channel = SimpleNamespace(provider="kling", base_url="https://api-beijing.klingai.com", api_key="test-key")
        model = SimpleNamespace(upstream_model="kling-v3", protocol_profile="kling_text2image")

        assert isinstance(get_provider(channel, model), KlingProvider)
        assert infer_protocol_profile("kling-v3", "image", "responses") == "kling_text2image"

    @pytest.mark.asyncio
    async def test_channel_model_persists_kling_request_cost_and_profile(self, db, seed_data):
        from app.api.admin.channels import add_channel_models
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="kling-config-channel",
            name="Kling 原厂图片",
            provider="kling",
            base_url="https://api-beijing.klingai.com",
            api_key="kling-test-key",
        )
        db.add(channel)
        await db.flush()

        await add_channel_models(
            channel.id,
            [{
                "model_name": "kling-v3",
                "upstream_model": "kling-v3",
                "endpoint_type": "responses",
                "price_per_request": 0.2,
                "fixed_parameters": {"resolution": "2k"},
            }],
            db,
            seed_data["admin"],
        )

        from sqlalchemy import select

        row = (await db.execute(
            select(ChannelModel).where(ChannelModel.channel_id == channel.id)
        )).scalar_one()
        assert row.endpoint_type == "responses"
        assert row.price_per_request == 0.2
        assert row.protocol_profile == "kling_text2image"

    @pytest.mark.asyncio
    async def test_channel_model_persists_second_cost_and_pricing_mode(self, db, seed_data):
        from app.api.admin.channels import add_channel_models
        from app.models.channel import Channel, ChannelModel
        from sqlalchemy import select

        channel = Channel(
            id="vidu-second-cost-channel",
            name="Vidu 原生视频",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-test-key",
        )
        db.add(channel)
        await db.flush()

        await add_channel_models(
            channel.id,
            [{
                "model_name": "viduq3-pro",
                "upstream_model": "viduq3-pro",
                "endpoint_type": "responses",
                "protocol_profile": "vidu_text2video",
                "pricing_mode": "second",
                "price_per_second": 0.12,
                "fixed_parameters": {"resolution": "720p"},
                "allowed_parameters": {
                    "duration": {"min": 1, "max": 16, "step": 1, "default": 5},
                },
            }],
            db,
            seed_data["admin"],
        )

        row = (await db.execute(
            select(ChannelModel).where(ChannelModel.channel_id == channel.id)
        )).scalar_one()
        assert row.pricing_mode == "second"
        assert row.price_per_second == 0.12
        assert row.price_source == "manual"

    @pytest.mark.asyncio
    async def test_routed_provider_uses_the_actual_channel_cost(self, db, seed_data):
        """路由命中哪个渠道，成本就必须取该渠道模型，而不是发布模型的参考成本。"""
        from app.core.billing import calculate_cost
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import ModelProvider, PublishedModel

        channel = Channel(
            id="actual-cost-channel",
            name="实际成本渠道",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-test-key",
        )
        channel_model = ChannelModel(
            id="actual-cost-channel-model",
            channel=channel,
            model_name="viduq3-pro",
            upstream_model="viduq3-pro",
            pricing_mode="second",
            price_per_second=0.12,
        )
        published = PublishedModel(
            id="actual-cost-published-model",
            model_id="viduq3-pro",
            category="video",
            is_published=True,
            pricing_mode="second",
            # 发布模型中历史保留的成本不可覆盖渠道实际成本。
            cost_per_second=0.30,
            sale_per_second=0.50,
        )
        binding = ModelProvider(
            id="actual-cost-binding",
            published_model=published,
            channel=channel,
            upstream_model="viduq3-pro",
        )
        db.add_all([channel, channel_model, published, binding])
        await db.flush()

        cost, charge = calculate_cost(
            binding,
            prompt_tokens=0,
            completion_tokens=0,
            billed_seconds=5,
        )

        assert binding.cost_per_second == 0.12
        assert cost == 0.6
        assert charge == 2.5

    @pytest.mark.asyncio
    async def test_second_billing_falls_back_to_published_cost_when_bound_sku_has_no_second_price(self, db, seed_data):
        from app.core.billing import calculate_cost
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import ModelProvider, PublishedModel

        channel = Channel(
            id="fallback-second-cost-channel",
            name="按秒成本回退渠道",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="test-key",
        )
        channel_model = ChannelModel(
            id="fallback-second-cost-channel-model",
            channel=channel,
            model_name="wan2.6-t2v",
            upstream_model="wan2.6-t2v",
            pricing_mode="request",
            price_per_request=0.474,
            price_per_second=0.0,
        )
        published = PublishedModel(
            id="fallback-second-cost-published",
            model_id="wan2.6-t2v",
            category="video",
            is_published=True,
            pricing_mode="second",
            cost_per_second=0.474,
            sale_per_second=0.6,
        )
        binding = ModelProvider(
            id="fallback-second-cost-binding",
            published_model=published,
            channel=channel,
            upstream_model="wan2.6-t2v",
            channel_model_id=channel_model.id,
        )
        db.add_all([channel, channel_model, published, binding])
        await db.flush()

        cost, charge = calculate_cost(
            binding,
            prompt_tokens=0,
            completion_tokens=0,
            billed_seconds=5,
        )

        assert binding.cost_per_second == 0.474
        assert cost == 2.37
        assert charge == 3.0

    @pytest.mark.asyncio
    async def test_published_model_exposes_each_bound_channel_cost_reference(self, db, seed_data):
        """发布模型页只能参考渠道成本，不能把它误当作统一用户售价。"""
        from app.api.admin.published_models import _model_to_dict
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import ModelProvider, PublishedModel

        channel = Channel(
            id="published-cost-reference-channel",
            name="视频渠道 A",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-test-key",
        )
        channel_model = ChannelModel(
            id="published-cost-reference-channel-model",
            channel=channel,
            model_name="viduq3-pro",
            upstream_model="viduq3-pro",
            pricing_mode="second",
            price_per_second=0.18,
            price_source="manual",
        )
        published = PublishedModel(
            id="published-cost-reference-model",
            model_id="viduq3-pro-reference",
            category="video",
            is_published=True,
            pricing_mode="second",
            sale_per_second=0.50,
        )
        ModelProvider(
            id="published-cost-reference-binding",
            published_model=published,
            channel=channel,
            upstream_model="viduq3-pro",
        )
        db.add_all([channel, channel_model, published])
        await db.flush()

        payload = _model_to_dict(published)
        reference = payload["provider_channels"][0]

        assert reference["pricing_mode"] == "second"
        assert reference["price_per_second"] == 0.18
        assert reference["price_source"] == "manual"
        assert reference["cost_confirmed"] is True

    @pytest.mark.asyncio
    async def test_smart_discovery_exposes_confirmed_channel_cost_metadata(self, db, seed_data):
        """智能聚合发布弹窗也必须获得渠道侧的完整成本确认状态。"""
        from app.api.admin.published_models import smart_discover
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="smart-confirmed-cost-channel",
            name="智能发现视频渠道",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-test-key",
        )
        channel_model = ChannelModel(
            id="smart-confirmed-cost-sku",
            channel=channel,
            model_name="smart-confirmed-video",
            upstream_model="smart-confirmed-video",
            pricing_mode="second",
            price_per_second=0.625,
            price_source="manual",
        )
        db.add_all([channel, channel_model])
        await db.flush()

        payload = await smart_discover(db=db, _=seed_data["admin"])
        group = next(item for item in payload["models"] if item["suggested_name"] == "smart-confirmed-video")
        discovered = next(item for item in group["channels"] if item["channel_model_id"] == channel_model.id)

        assert discovered["pricing_mode"] == "second"
        assert discovered["price_per_second"] == 0.625
        assert discovered["price_source"] == "manual"
        assert discovered["cost_confirmed"] is True

    @pytest.mark.asyncio
    async def test_smart_discovery_dedupes_equivalent_channel_skus(self, db, seed_data):
        """同一渠道同一上游模型的等价重复 SKU 不应在智能发现卡片里重复展示。"""
        from app.api.admin.published_models import smart_discover
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="smart-duplicate-fsai-channel",
            name="FSAI渠道",
            provider="openai",
            base_url="https://fsai.example.com/v1",
            api_key="fsai-test-key",
        )
        duplicate_models = [
            ChannelModel(
                id=f"smart-duplicate-fsai-sku-{index}",
                channel=channel,
                model_name="claude-sonnet-4-6-thinking",
                upstream_model="claude-sonnet-4-6-thinking",
                input_price=1.0,
                output_price=2.0,
            )
            for index in range(4)
        ]
        duplicate_models[2].price_source = "manual"
        duplicate_models[2].test_status = "ok"
        db.add_all([channel, *duplicate_models])
        await db.flush()

        payload = await smart_discover(db=db, _=seed_data["admin"])
        group = next(item for item in payload["models"] if item["suggested_name"] == "claude-sonnet-4-6-thinking")
        fsai_channels = [item for item in group["channels"] if item["channel_id"] == channel.id]

        assert len(fsai_channels) == 1
        assert fsai_channels[0]["channel_model_id"] == duplicate_models[2].id

    @pytest.mark.asyncio
    async def test_smart_discovery_uses_kling_image_sku_contract_for_category(self, db, seed_data):
        """Kling 图片 SKU 不能因为模型名包含 kling-v3 被误归为视频。"""
        from app.api.admin.published_models import smart_discover
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="smart-kling-image-channel",
            name="Kling 原厂 - 图片资源",
            provider="kling",
            base_url="https://api-beijing.klingai.com",
            api_key="kling-test-key",
        )
        channel_model = ChannelModel(
            id="smart-kling-image-sku",
            channel=channel,
            model_name="kling-v3-2k",
            upstream_model="kling-v3",
            public_model_key="kling-v3-2k",
            endpoint_type="images_generations",
            protocol_profile="kling_text2image",
            pricing_mode="request",
            price_per_request=0.2,
            price_source="manual",
        )
        db.add_all([channel, channel_model])
        await db.flush()

        payload = await smart_discover(db=db, _=seed_data["admin"])
        group = next(item for item in payload["models"] if item["suggested_name"] == "kling-v3-2k")
        discovered = next(item for item in group["channels"] if item["channel_model_id"] == channel_model.id)

        assert group["category"] == "image"
        assert discovered["endpoint_type"] == "images_generations"
        assert discovered["protocol_profile"] == "kling_text2image"

    @pytest.mark.asyncio
    async def test_published_price_sync_preserves_existing_second_sale(self, db, seed_data):
        """自动同步秒计费成本时，不能覆盖管理员配置的平台售价。"""
        from app.core.pricing_sync import sync_published_model_pricing
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import ModelProvider, PublishedModel

        channel = Channel(
            id="second-price-sync-channel",
            name="秒计费同步渠道",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-test-key",
        )
        channel_model = ChannelModel(
            id="second-price-sync-sku",
            channel=channel,
            model_name="viduq3-pro",
            upstream_model="viduq3-pro",
            pricing_mode="second",
            price_per_second=0.625,
            price_source="synced",
        )
        published = PublishedModel(
            id="second-price-sync-published",
            model_id="viduq3-pro-textTovideo-720p",
            category="video",
            is_published=True,
            pricing_mode="second",
            cost_per_second=0.4,
            sale_per_second=0.8125,
            cap_per_second=0.0,
        )
        ModelProvider(
            id="second-price-sync-binding",
            published_model=published,
            channel=channel,
            upstream_model="viduq3-pro",
            channel_model_id=channel_model.id,
        )
        db.add_all([channel, channel_model, published])
        await db.flush()

        result = await sync_published_model_pricing(db, model_id=published.model_id)
        await db.flush()
        await db.refresh(published)

        assert result["updated"] == 1
        assert published.pricing_mode == "second"
        assert published.cost_per_second == 0.625
        assert published.sale_per_second == 0.8125
        assert published.cap_per_second == 0.0

    @pytest.mark.asyncio
    async def test_published_price_sync_suggests_second_sale_above_reference_price(self, db, seed_data):
        """原厂公开参考价不是售价上限，空售价按倍率生成时允许高于参考价。"""
        from app.core.pricing_sync import sync_published_model_pricing
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import ModelProvider, PublishedModel

        channel = Channel(
            id="second-price-sync-reference-channel",
            name="秒计费参考价渠道",
            provider="vidu",
            base_url="https://api.vidu.cn",
            api_key="vidu-test-key",
        )
        channel_model = ChannelModel(
            id="second-price-sync-reference-sku",
            channel=channel,
            model_name="viduq3-pro",
            upstream_model="viduq3-pro",
            pricing_mode="second",
            price_per_second=0.625,
            price_source="synced",
        )
        published = PublishedModel(
            id="second-price-sync-reference-published",
            model_id="viduq3-pro-reference",
            category="video",
            is_published=True,
            pricing_mode="second",
            cost_per_second=0.4,
            sale_per_second=0.0,
            cap_per_second=0.625,
            markup_ratio=1.3,
        )
        ModelProvider(
            id="second-price-sync-reference-binding",
            published_model=published,
            channel=channel,
            upstream_model="viduq3-pro",
            channel_model_id=channel_model.id,
        )
        db.add_all([channel, channel_model, published])
        await db.flush()

        result = await sync_published_model_pricing(db, model_id=published.model_id)
        await db.flush()
        await db.refresh(published)

        assert result["updated"] == 1
        assert published.cost_per_second == 0.625
        assert published.cap_per_second == 0.625
        assert published.sale_per_second == 0.8125


class TestPlaygroundPersistence:
    @pytest.mark.asyncio
    async def test_run_update_refreshes_billing_from_usage_log(self, db, seed_data):
        from app.api.playground import (
            PlaygroundRunCreate,
            PlaygroundRunUpdate,
            PlaygroundSessionCreate,
            create_run,
            create_session,
            update_run,
        )
        from app.models.playground import PlaygroundRun
        from app.models.usage import UsageLog

        request_id = "playground-video-billing-refresh"
        db.add(
            UsageLog(
                id="playground-video-billing-refresh-usage",
                request_id=request_id,
                api_key_id=seed_data["key"].id,
                user_id=seed_data["user"].id,
                org_id=seed_data["org"].id,
                channel_id=seed_data["channel"].id,
                model="viduq3-pro-textTovideo-720p",
                upstream_model="viduq3-pro",
                request_type="video",
                status="success",
                billing_unit="second",
                pricing_mode_snapshot="second",
                billed_seconds=5,
                cost=3.086,
                charge=4.0625,
                sale_per_second_snapshot=0.8125,
                cost_per_second_snapshot=0.6172,
            )
        )
        await db.flush()

        session = await create_session(
            PlaygroundSessionCreate(type="video", title="视频计费回填"),
            user=seed_data["user"],
            db=db,
        )
        run = await create_run(
            session["id"],
            PlaygroundRunCreate(type="video", request_id=request_id),
            user=seed_data["user"],
            db=db,
        )
        stored_run = await db.get(PlaygroundRun, run["id"])
        stored_run.charge = 0.0
        stored_run.cost = 3.086
        await db.flush()

        updated = await update_run(
            run["id"],
            PlaygroundRunUpdate(status="success", request_id=request_id, charge=0.0, cost=3.086),
            user=seed_data["user"],
            db=db,
        )

        assert updated["charge"] == 4.0625
        assert updated["cost"] == 3.086
        assert updated["billed_seconds"] == 5

    @pytest.mark.asyncio
    async def test_super_admin_image_run_reads_actual_channel_from_usage_log(self, db, seed_data):
        from app.api.playground import (
            PlaygroundRunCreate,
            PlaygroundSessionCreate,
            create_run,
            create_session,
            get_session,
        )
        from app.models.usage import UsageLog

        request_id = "playground-image-channel"
        db.add(
            UsageLog(
                id="playground-image-channel-usage",
                request_id=request_id,
                api_key_id=seed_data["key"].id,
                user_id=seed_data["admin"].id,
                channel_id=seed_data["channel"].id,
                model="viduq2",
                upstream_model="viduq2",
                request_type="image",
            )
        )
        await db.flush()

        session = await create_session(
            PlaygroundSessionCreate(type="image", title="图像渠道可见性"),
            user=seed_data["admin"],
            db=db,
        )
        await create_run(
            session["id"],
            PlaygroundRunCreate(type="image", request_id=request_id),
            user=seed_data["admin"],
            db=db,
        )

        run = (await get_session(session["id"], user=seed_data["admin"], db=db))["runs"][0]
        assert run["actual_channel_name"] == "Test OpenAI"

    @pytest.mark.asyncio
    async def test_actual_channel_name_is_only_in_super_admin_playground_runs(self, db, seed_data):
        from app.api.playground import (
            PlaygroundRunCreate,
            PlaygroundSessionCreate,
            create_run,
            create_session,
            get_session,
        )
        from app.core.task_service import task_to_dict
        from app.models.channel import Channel
        from app.models.task import AsyncTask
        from app.models.user import User

        org_admin = User(
            id="playground-org-admin",
            username="playgroundorgadmin",
            email="playground-org-admin@example.com",
            hashed_password="not-used-in-this-direct-endpoint-test",
            role="org_admin",
            org_id=seed_data["org"].id,
        )
        channel = Channel(
            id="playground-actual-channel",
            name="Test Channel",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="not-returned",
        )
        db.add_all([org_admin, channel])
        await db.flush()

        task_owners = [seed_data["admin"], org_admin]
        tasks = []
        for index, owner in enumerate(task_owners):
            task = AsyncTask(
                id=f"playground-actual-channel-task-{index}",
                task_type="video",
                user_id=owner.id,
                api_key_id=seed_data["key"].id,
                channel_id=channel.id,
            )
            db.add(task)
            tasks.append(task)
        await db.flush()

        snapshots = []
        for owner, task in zip(
            [seed_data["admin"], org_admin, seed_data["user"]],
            [tasks[0], tasks[1], tasks[0]],
        ):
            session = await create_session(
                PlaygroundSessionCreate(type="video", title="渠道可见性"), user=owner, db=db
            )
            await create_run(
                session["id"],
                PlaygroundRunCreate(type="video", async_task_id=task.id),
                user=owner,
                db=db,
            )
            snapshots.append((await get_session(session["id"], user=owner, db=db))["runs"][0])

        super_admin_run, org_admin_run, user_run = snapshots

        assert super_admin_run["actual_channel_name"] == "Test Channel"
        assert "actual_channel_name" not in org_admin_run
        assert "actual_channel_name" not in user_run
        assert "task_status" not in user_run
        assert "actual_channel_name" not in task_to_dict(tasks[0])

        # 旧的测试广场记录有时只保存 task_id；它也应当从同一异步任务读取实际渠道。
        legacy_session = await create_session(
            PlaygroundSessionCreate(type="video", title="旧任务渠道可见性"),
            user=seed_data["admin"],
            db=db,
        )
        await create_run(
            legacy_session["id"],
            PlaygroundRunCreate(type="video", task_id=tasks[0].id),
            user=seed_data["admin"],
            db=db,
        )
        legacy_run = (await get_session(legacy_session["id"], user=seed_data["admin"], db=db))["runs"][0]
        assert legacy_run["actual_channel_name"] == "Test Channel"

    @pytest.mark.asyncio
    async def test_session_run_artifact_lifecycle(self, db, seed_data):
        from app.api.playground import (
            PlaygroundArtifactCreate,
            PlaygroundRunCreate,
            PlaygroundSessionCreate,
            create_artifact,
            create_run,
            create_session,
            delete_session,
            get_session,
        )

        user = seed_data["user"]
        session = await create_session(
            PlaygroundSessionCreate(
                type="image",
                title="图片会话",
                default_model="gpt-image-test",
                storage_summary={"policy": "browser_local"},
            ),
            user=user,
            db=db,
        )
        run = await create_run(
            session["id"],
            PlaygroundRunCreate(
                type="image",
                prompt="生成一张产品图",
                status="success",
                charge=0.12,
                output_text="{}",
            ),
            user=user,
            db=db,
        )
        artifact = await create_artifact(
            run["id"],
            PlaygroundArtifactCreate(
                type="image",
                storage_backend="browser_indexeddb",
                local_key="playground:image:test",
                metadata_json={"width": 1024},
            ),
            user=user,
            db=db,
        )
        detail = await get_session(session["id"], user=user, db=db)

        assert detail["total_runs"] == 1
        assert detail["total_charge"] == 0.12
        assert detail["runs"][0]["prompt"] == "生成一张产品图"
        assert detail["runs"][0]["artifacts"][0]["id"] == artifact["id"]
        assert detail["runs"][0]["artifacts"][0]["storage_backend"] == "browser_indexeddb"

        deleted = await delete_session(session["id"], user=user, db=db)
        assert deleted == {"ok": True}

    @pytest.mark.asyncio
    async def test_session_summary_is_scoped_to_current_user(self, db, seed_data):
        from app.api.playground import (
            PlaygroundRunCreate,
            PlaygroundSessionCreate,
            create_run,
            create_session,
            session_summary,
        )

        user = seed_data["user"]
        admin = seed_data["admin"]
        user_chat = await create_session(PlaygroundSessionCreate(type="chat", title="用户对话"), user=user, db=db)
        await create_run(user_chat["id"], PlaygroundRunCreate(type="chat", prompt="一次", status="success"), user=user, db=db)
        await create_run(user_chat["id"], PlaygroundRunCreate(type="chat", prompt="二次", status="success"), user=user, db=db)
        user_image = await create_session(PlaygroundSessionCreate(type="image", title="用户图像"), user=user, db=db)
        await create_run(user_image["id"], PlaygroundRunCreate(type="image", prompt="图片", status="success"), user=user, db=db)

        admin_chat = await create_session(PlaygroundSessionCreate(type="chat", title="管理员对话"), user=admin, db=db)
        await create_run(admin_chat["id"], PlaygroundRunCreate(type="chat", prompt="不要计入用户", status="success"), user=admin, db=db)

        summary = await session_summary(user=user, db=db)

        assert summary["by_type"]["chat"]["session_count"] == 1
        assert summary["by_type"]["chat"]["run_count"] == 2
        assert summary["by_type"]["image"]["session_count"] == 1
        assert summary["by_type"]["image"]["run_count"] == 1
        assert "video" not in summary["by_type"]


# ============================================================
# 1. 错误码标准化测试
# ============================================================

class TestErrorCodes:
    def test_concise_model_error_handles_unread_streaming_http_response(self):
        import httpx
        from app.core.user_errors import concise_model_error

        class UnreadResponse:
            status_code = 400
            reason_phrase = "Bad Request"

            def json(self):
                raise httpx.ResponseNotRead()

            @property
            def text(self):
                raise httpx.ResponseNotRead()

        request = httpx.Request("POST", "https://example.com/v1/chat/completions")
        exc = httpx.HTTPStatusError("bad request", request=request, response=UnreadResponse())

        assert concise_model_error(exc) == "上游请求失败（HTTP 400）：Bad Request"

    def test_classify_status_codes(self):
        from app.core.errors import ChannelErrorType, ErrorCode
        assert ChannelErrorType.classify(401) == ErrorCode.CHANNEL_AUTH_ERROR
        assert ChannelErrorType.classify(429) == ErrorCode.CHANNEL_RATE_LIMITED
        assert ChannelErrorType.classify(503) == ErrorCode.UPSTREAM_OVERLOADED
        assert ChannelErrorType.classify(504) == ErrorCode.UPSTREAM_TIMEOUT

    def test_classify_by_message(self):
        from app.core.errors import ChannelErrorType, ErrorCode
        assert ChannelErrorType.classify(400, "insufficient_quota") == ErrorCode.CHANNEL_QUOTA_EXCEEDED
        assert ChannelErrorType.classify(400, "content_policy_violation") == ErrorCode.CONTENT_FILTERED
        assert ChannelErrorType.classify(500, "server overloaded") == ErrorCode.UPSTREAM_OVERLOADED

    def test_retryable(self):
        from app.core.errors import ChannelErrorType, ErrorCode
        assert ChannelErrorType.is_retryable(ErrorCode.CHANNEL_TIMEOUT) is True
        assert ChannelErrorType.is_retryable(ErrorCode.UPSTREAM_TIMEOUT) is True
        assert ChannelErrorType.is_retryable(ErrorCode.CHANNEL_AUTH_ERROR) is False

    def test_should_disable(self):
        from app.core.errors import ChannelErrorType, ErrorCode
        assert ChannelErrorType.should_disable_channel(ErrorCode.CHANNEL_AUTH_ERROR) is True
        assert ChannelErrorType.should_disable_channel(ErrorCode.CHANNEL_QUOTA_EXCEEDED) is True
        assert ChannelErrorType.should_disable_channel(ErrorCode.UPSTREAM_TIMEOUT) is False

    def test_client_error(self):
        from app.core.errors import ChannelErrorType, ErrorCode
        assert ChannelErrorType.is_client_error(ErrorCode.CONTENT_FILTERED) is True
        assert ChannelErrorType.is_client_error(ErrorCode.MODEL_NOT_FOUND) is True

    def test_api_error(self):
        from app.core.errors import APIError, ErrorCode
        err = APIError(ErrorCode.QUOTA_EXCEEDED, "额度已用完", 429)
        d = err.to_dict()
        assert d["error"]["code"] == 3001
        assert d["error"]["type"] == "quota_exceeded"


# ============================================================
# 2. 令牌桶限流测试
# ============================================================

class TestTokenBucket:
    def test_group_rate_limits(self):
        from app.core.token_bucket import get_group_rate_limit
        cap, rate = get_group_rate_limit("free")
        assert cap == 10
        assert rate == 1.0
        cap, rate = get_group_rate_limit("enterprise")
        assert cap == 600
        assert rate == 20.0
        cap, rate = get_group_rate_limit("unlimited")
        assert cap == 0  # 不限

    @pytest.mark.asyncio
    async def test_token_bucket_allow_no_redis(self):
        """Redis 不可用时应退化为允许"""
        from app.core.token_bucket import token_bucket_allow
        with patch("app.core.rate_limiter.get_redis", side_effect=Exception("no redis")):
            allowed, info = await token_bucket_allow("test-key", 10, 1.0)
            assert allowed is True


class TestRechargeLedger:
    @pytest.mark.asyncio
    async def test_mock_recharge_has_linked_order_no(self, db, seed_data):
        from sqlalchemy import select

        from app.api.admin.recharge_records import list_recharge_records
        from app.api.payment import mock_recharge
        from app.models.payment import Payment, RechargeRecord

        result = await mock_recharge(amount=88.5, db=db, user=seed_data["admin"])
        assert result["order_no"].startswith("MOCK")

        payment = (
            await db.execute(
                select(Payment).where(Payment.order_no == result["order_no"])
            )
        ).scalar_one()
        record = (
            await db.execute(
                select(RechargeRecord).where(RechargeRecord.payment_id == payment.id)
            )
        ).scalar_one()

        assert payment.status == "paid"
        assert payment.payment_method == "mock"
        assert record.id

        ledger = await list_recharge_records(
            page=1,
            page_size=20,
            db=db,
            _=seed_data["admin"],
        )
        assert ledger["items"]
        assert ledger["items"][0]["payment_id"] == payment.id
        assert ledger["items"][0]["order_no"] == payment.order_no


class _FakeFormRequest:
    def __init__(self, params):
        self._params = params

    async def form(self):
        return self._params


class _FakeRedis:
    def __init__(self):
        self._values = {}
        self._expiries = {}

    async def ttl(self, key):
        return self._expiries.get(key, -1)

    async def set(self, key, value, ex=None):
        self._values[key] = value
        if ex is not None:
            self._expiries[key] = ex

    async def get(self, key):
        return self._values.get(key)

    async def delete(self, *keys):
        for key in keys:
            self._values.pop(key, None)
            self._expiries.pop(key, None)


class TestPaymentSecurity:
    def test_recharge_request_only_allows_alipay(self):
        from pydantic import ValidationError
        from app.schemas.schemas import RechargeRequest

        ok = RechargeRequest(amount=10, payment_method="alipay")
        assert ok.payment_method == "alipay"

        with pytest.raises(ValidationError):
            RechargeRequest(amount=10, payment_method="wechat")

    @pytest.mark.asyncio
    async def test_alipay_notify_rejects_missing_verification_material(self, db, seed_data):
        from app.api.payment import alipay_notify
        from app.models.payment import Payment

        payment = Payment(
            id="pay-ali-missing-key",
            order_no="OG-ALI-MISSING-KEY",
            user_id=seed_data["user"].id,
            org_id=seed_data["user"].org_id,
            amount=10.0,
            payment_method="alipay",
            status="pending",
        )
        db.add(payment)
        await db.commit()

        @asynccontextmanager
        async def fake_session():
            yield db

        req = _FakeFormRequest({
            "app_id": "app-test",
            "sign": "sig",
            "trade_status": "TRADE_SUCCESS",
            "out_trade_no": payment.order_no,
            "trade_no": "ALI-TRADE-1",
            "total_amount": "10.00",
        })

        with patch("app.api.payment.get_settings", return_value=SimpleNamespace(ALIPAY_APP_ID="app-test")), \
             patch("app.api.payment._get_alipay_public_key_pem", return_value=""), \
             patch("app.api.payment.async_session", lambda: fake_session()):
            result = await alipay_notify(req)

        await db.refresh(payment)
        assert result == "fail"
        assert payment.status == "pending"

    @pytest.mark.asyncio
    async def test_alipay_notify_rejects_amount_mismatch(self, db, seed_data):
        from app.api.payment import alipay_notify
        from app.models.payment import Payment

        payment = Payment(
            id="pay-ali-mismatch",
            order_no="OG-ALI-MISMATCH",
            user_id=seed_data["user"].id,
            org_id=seed_data["user"].org_id,
            amount=10.0,
            payment_method="alipay",
            status="pending",
        )
        db.add(payment)
        await db.commit()

        @asynccontextmanager
        async def fake_session():
            yield db

        req = _FakeFormRequest({
            "app_id": "app-test",
            "sign": "sig",
            "trade_status": "TRADE_SUCCESS",
            "out_trade_no": payment.order_no,
            "trade_no": "ALI-TRADE-2",
            "total_amount": "88.00",
        })

        with patch("app.api.payment.get_settings", return_value=SimpleNamespace(ALIPAY_APP_ID="app-test")), \
             patch("app.api.payment._get_alipay_public_key_pem", return_value="pem"), \
             patch("app.api.payment.alipay_rsa2_verify", return_value=True), \
             patch("app.api.payment.async_session", lambda: fake_session()):
            result = await alipay_notify(req)

        await db.refresh(payment)
        assert result == "fail"
        assert payment.status == "pending"

    @pytest.mark.asyncio
    async def test_alipay_notify_marks_payment_paid_after_validation(self, db, seed_data):
        from app.api.payment import alipay_notify
        from app.models.payment import Payment

        payment = Payment(
            id="pay-ali-success",
            order_no="OG-ALI-SUCCESS",
            user_id=seed_data["user"].id,
            org_id=seed_data["user"].org_id,
            amount=10.0,
            payment_method="alipay",
            status="pending",
        )
        db.add(payment)
        await db.commit()

        @asynccontextmanager
        async def fake_session():
            yield db

        req = _FakeFormRequest({
            "app_id": "app-test",
            "sign": "sig",
            "trade_status": "TRADE_SUCCESS",
            "out_trade_no": payment.order_no,
            "trade_no": "ALI-TRADE-3",
            "total_amount": "10.00",
        })

        with patch("app.api.payment.get_settings", return_value=SimpleNamespace(ALIPAY_APP_ID="app-test")), \
             patch("app.api.payment._get_alipay_public_key_pem", return_value="pem"), \
             patch("app.api.payment.alipay_rsa2_verify", return_value=True), \
             patch("app.api.payment.async_session", lambda: fake_session()):
            result = await alipay_notify(req)

        await db.refresh(payment)
        assert result == "success"
        assert payment.status == "paid"
        assert payment.trade_no == "ALI-TRADE-3"


# ============================================================
# 3. 注册安全与邮箱验证码测试
# ============================================================

class TestRegisterSecurity:
    @pytest.mark.asyncio
    async def test_register_status_defaults_closed(self, db):
        from app.api.auth import register_status

        result = await register_status(db=db)
        assert result["allow_register"] is False
        assert result["email_verification_required"] is True

    @pytest.mark.asyncio
    async def test_send_register_code_stores_code_and_sends_email(self):
        from app.core.register_verification import send_register_code

        redis = _FakeRedis()
        sent = AsyncMock()
        fake_settings = SimpleNamespace(
            REGISTER_SEND_LIMIT_PER_EMAIL_HOUR=5,
            REGISTER_SEND_LIMIT_PER_IP_HOUR=20,
            REGISTER_CODE_EXPIRE_SECONDS=600,
            REGISTER_CODE_COOLDOWN_SECONDS=60,
        )

        with patch("app.core.register_verification.get_settings", return_value=fake_settings), \
             patch("app.core.register_verification.get_redis", AsyncMock(return_value=redis)), \
             patch("app.core.register_verification.check_rate_limit", AsyncMock(return_value=True)), \
             patch("app.core.register_verification.send_email", sent):
            cooldown = await send_register_code("User@Example.com", "127.0.0.1")

        assert cooldown == 60
        assert redis._expiries["register:code:user@example.com"] == 600
        assert redis._expiries["register:cooldown:user@example.com"] == 60
        assert redis._values["register:code:user@example.com"].isdigit()
        sent.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_verify_register_code_consumes_code(self):
        from fastapi import HTTPException

        from app.core.register_verification import verify_register_code

        redis = _FakeRedis()
        await redis.set("register:code:user@example.com", "123456", ex=600)

        with patch("app.core.register_verification.get_redis", AsyncMock(return_value=redis)):
            await verify_register_code("user@example.com", "123456")
            assert await redis.get("register:code:user@example.com") is None

        await redis.set("register:code:user@example.com", "654321", ex=600)
        with patch("app.core.register_verification.get_redis", AsyncMock(return_value=redis)):
            with pytest.raises(HTTPException):
                await verify_register_code("user@example.com", "111111")

    @pytest.mark.asyncio
    async def test_register_send_code_rejects_existing_email(self, db):
        from sqlalchemy import select

        from fastapi import HTTPException

        from app.api.auth import register_send_code
        from app.core.auth import hash_password
        from app.models.config import AuditLog, SystemConfig
        from app.models.user import User
        from app.schemas.schemas import RegisterCodeRequest

        db.add(SystemConfig(key="allow_register", value="true", description="test"))
        db.add(User(
            id="existing-user",
            username="existing",
            email="Used@Example.com ",
            hashed_password=hash_password("StrongPass1"),
            role="user",
            session_nonce="nonce-existing",
        ))
        await db.commit()

        request = SimpleNamespace(
            client=SimpleNamespace(host="127.0.0.1"),
            headers={"user-agent": "pytest"},
        )

        with patch("app.api.auth.prepare_register_code_request", AsyncMock(return_value=60)), \
             patch("app.api.auth.send_register_code", AsyncMock()) as send_mock:
            with pytest.raises(HTTPException) as exc_info:
                await register_send_code(
                    RegisterCodeRequest(email="used@example.com"),
                    request=request,
                    db=db,
                )

        send_mock.assert_not_awaited()
        assert exc_info.value.status_code == 400
        assert exc_info.value.detail == "该邮箱已注册，请更换其他邮箱"
        audit = (
            await db.execute(select(AuditLog).where(AuditLog.action == "register_send_code"))
        ).scalar_one()
        detail = json.loads(audit.detail)
        assert detail["result"] == "duplicate_email"
        assert detail["email_domain"] == "example.com"
        assert "used@example.com" not in audit.detail

    @pytest.mark.asyncio
    async def test_register_keeps_gift_and_initial_api_key(self, db):
        from app.api.auth import register
        from app.models.api_key import ApiKey
        from app.models.config import AuditLog, SystemConfig
        from app.models.user import User
        from app.schemas.schemas import RegisterRequest
        from sqlalchemy import select

        db.add(SystemConfig(key="allow_register", value="true", description="test"))
        await db.commit()

        request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={})
        payload = RegisterRequest(
            username="newuser",
            email="newuser@example.com",
            verification_code="123456",
            password="StrongPass1",
            accepted_terms=True,
            accepted_privacy=True,
            legal_versions={"terms": "v0.2", "privacy": "v0.2"},
        )

        with patch("app.api.auth.check_rate_limit", AsyncMock(return_value=True)), \
             patch("app.api.auth.verify_register_code", AsyncMock(return_value=None)):
            result = await register(payload, request=request, db=db)

        user = (
            await db.execute(select(User).where(User.username == "newuser"))
        ).scalar_one()
        key = (
            await db.execute(select(ApiKey).where(ApiKey.user_id == user.id))
        ).scalar_one()

        assert result["gifted_amount"] == 5.0
        assert result["initial_api_key"] == key.key
        assert user.email == "newuser@example.com"
        assert user.balance == 5.0
        assert key.rate_limit == 20
        audit = (
            await db.execute(select(AuditLog).where(AuditLog.action == "self_register"))
        ).scalar_one()
        detail = json.loads(audit.detail)
        assert detail["result"] == "success"
        assert detail["email_domain"] == "example.com"
        assert detail["api_key_id"] == key.id
        assert "newuser@example.com" not in audit.detail


# ============================================================
# 4. 渠道亲和性路由测试
# ============================================================

class TestChannelAffinity:
    @pytest.mark.asyncio
    async def test_set_and_get_affinity(self):
        from app.core.channel_affinity import set_affinity_channel, get_affinity_channel, _lru_cache
        _lru_cache.clear()

        # 无 Redis 时走内存
        with patch("app.core.rate_limiter.get_redis", side_effect=Exception("no redis")):
            await set_affinity_channel("user-1", "gpt-4o", "ch-1")
            result = await get_affinity_channel("user-1", "gpt-4o")
            assert result == "ch-1"

    @pytest.mark.asyncio
    async def test_no_affinity_returns_none(self):
        from app.core.channel_affinity import get_affinity_channel, _lru_cache
        _lru_cache.clear()
        with patch("app.core.rate_limiter.get_redis", side_effect=Exception("no redis")):
            result = await get_affinity_channel("user-999", "gpt-4o")
            assert result is None

    @pytest.mark.asyncio
    async def test_remove_affinity(self):
        from app.core.channel_affinity import set_affinity_channel, remove_affinity_channel, get_affinity_channel, _lru_cache
        _lru_cache.clear()
        with patch("app.core.rate_limiter.get_redis", side_effect=Exception("no redis")):
            await set_affinity_channel("user-1", "gpt-4o", "ch-1")
            await remove_affinity_channel("user-1", "gpt-4o")
            result = await get_affinity_channel("user-1", "gpt-4o")
            assert result is None

    @pytest.mark.asyncio
    async def test_lru_eviction(self):
        from app.core.channel_affinity import _lru_cache, _lru_set, _MAX_LRU_SIZE
        _lru_cache.clear()
        # 填满缓存
        for i in range(_MAX_LRU_SIZE + 100):
            _lru_set(f"key-{i}", f"ch-{i}", ttl=3600)
        # 缓存不应超过最大值
        assert len(_lru_cache) <= _MAX_LRU_SIZE

    @pytest.mark.asyncio
    async def test_affinity_stats(self):
        from app.core.channel_affinity import get_affinity_stats, _lru_cache
        _lru_cache.clear()
        stats = await get_affinity_stats()
        assert stats["memory_total"] == 0


# ============================================================
# 5. 内存缓存测试
# ============================================================

class TestTTLCache:
    def test_set_and_get(self):
        from app.core.cache import TTLCache
        cache = TTLCache(default_ttl=60)
        cache.set("k1", "v1")
        assert cache.get("k1") == "v1"

    def test_ttl_expiration(self):
        from app.core.cache import TTLCache
        cache = TTLCache(default_ttl=1)
        # 手动设置已过期的条目
        cache._store["k1"] = ("v1", time.time() - 1)
        assert cache.get("k1") is None

    def test_delete(self):
        from app.core.cache import TTLCache
        cache = TTLCache()
        cache.set("k1", "v1")
        cache.delete("k1")
        assert cache.get("k1") is None

    def test_invalidate_prefix(self):
        from app.core.cache import TTLCache
        cache = TTLCache()
        cache.set("channels:gpt-4o", [1, 2])
        cache.set("channels:gpt-3.5", [3])
        cache.set("alias:gpt4", "gpt-4o")
        cache.invalidate_prefix("channels:")
        assert cache.get("channels:gpt-4o") is None
        assert cache.get("alias:gpt4") == "gpt-4o"  # 不受影响


# ============================================================
# 5. 订阅系统测试
# ============================================================

class TestSubscription:
    @pytest.mark.asyncio
    async def test_activate_subscription(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, get_active_subscription
        plan = seed_data["plan"]
        user = seed_data["user"]

        sub = await activate_subscription(db, user.id, plan)
        assert sub.status == "active"
        assert sub.used_tokens == 0
        assert sub.current_period_end > datetime.utcnow()

        # 查找活跃订阅
        active = await get_active_subscription(db, user.id)
        assert active is not None
        assert active.id == sub.id

    @pytest.mark.asyncio
    async def test_pre_consume_success(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, pre_consume_subscription
        from app.models.subscription import SubscriptionPlan
        plan = seed_data["plan"]
        sub = await activate_subscription(db, seed_data["user"].id, plan)

        ok = await pre_consume_subscription(db, sub, plan, tokens=100, requests=1)
        assert ok is True
        assert sub.used_tokens == 100
        assert sub.used_requests == 1

    @pytest.mark.asyncio
    async def test_pre_consume_quota_exceeded(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, pre_consume_subscription
        plan = seed_data["plan"]
        sub = await activate_subscription(db, seed_data["user"].id, plan)
        sub.used_tokens = plan.quota_tokens - 10  # 接近上限

        ok = await pre_consume_subscription(db, sub, plan, tokens=100)
        assert ok is False  # 超额

    @pytest.mark.asyncio
    async def test_refund_subscription(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, pre_consume_subscription, refund_subscription
        plan = seed_data["plan"]
        sub = await activate_subscription(db, seed_data["user"].id, plan)

        await pre_consume_subscription(db, sub, plan, tokens=500, requests=1, amount=1.0)
        await refund_subscription(db, sub.id, tokens=500, requests=1, amount=1.0)
        await db.refresh(sub)
        assert sub.used_tokens == 0
        assert sub.used_requests == 0

    @pytest.mark.asyncio
    async def test_expire_subscription(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, expire_due_subscriptions
        from app.models.subscription import UserSubscription
        plan = seed_data["plan"]
        sub = await activate_subscription(db, seed_data["user"].id, plan)

        # 强制设为已过期
        sub.current_period_end = datetime.utcnow() - timedelta(hours=1)
        sub.auto_renew = False
        await db.flush()

        count = await expire_due_subscriptions(db)
        assert count == 1
        await db.refresh(sub)
        assert sub.status == "expired"

    @pytest.mark.asyncio
    async def test_auto_renew(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, expire_due_subscriptions
        plan = seed_data["plan"]
        sub = await activate_subscription(db, seed_data["user"].id, plan)

        # 过期但 auto_renew = True
        sub.current_period_end = datetime.utcnow() - timedelta(hours=1)
        sub.auto_renew = True
        sub.used_tokens = 500
        await db.flush()

        count = await expire_due_subscriptions(db)
        assert count == 0  # 自动续期，不算过期
        await db.refresh(sub)
        assert sub.status == "active"
        assert sub.used_tokens == 0  # 额度已重置
        assert sub.current_period_end > datetime.utcnow()

    @pytest.mark.asyncio
    async def test_get_subscription_usage(self, db, seed_data):
        from app.core.subscription_service import activate_subscription, get_subscription_usage, pre_consume_subscription
        plan = seed_data["plan"]
        sub = await activate_subscription(db, seed_data["user"].id, plan)
        await pre_consume_subscription(db, sub, plan, tokens=100, requests=5)

        usage = await get_subscription_usage(sub, plan)
        assert usage["tokens"]["used"] == 100
        assert usage["requests"]["used"] == 5
        assert usage["plan_name"] == "基础版"


# ============================================================
# 6. 异步任务系统测试
# ============================================================

class TestTaskService:
    @pytest.mark.asyncio
    async def test_public_task_response_is_stable_and_hides_upstream_payload(self, db, seed_data):
        from app.core.task_service import create_task, public_task_to_dict

        task = await create_task(
            db, task_type="video", user_id="user-1", api_key_id="key-1", action="viduq3-pro"
        )
        task.model_name = "viduq3-pro-720p"
        task.status = "success"
        task.progress = 140
        task.result_url = "https://cdn.example.com/result.mp4"
        task.result_data = {"state": "success", "creations": [{"url": task.result_url}]}
        task.upstream_task_id = "vidu-upstream-task"
        task.charge = 1.25
        await db.flush()

        payload = public_task_to_dict(task)

        assert payload["id"] == task.id
        assert payload["task_type"] == "video"
        assert payload["model_name"] == "viduq3-pro-720p"
        assert payload["status"] == "success"
        assert payload["progress"] == 100
        assert payload["result_url"] == "https://cdn.example.com/result.mp4"
        assert "upstream_task_id" not in payload
        assert "result_data" not in payload
        assert "charge" not in payload

    @pytest.mark.asyncio
    async def test_create_task(self, db, seed_data):
        from app.core.task_service import create_task, task_to_dict
        task = await create_task(
            db, task_type="midjourney", user_id="user-1",
            api_key_id="key-1", request_body='{"prompt": "test"}',
            action="imagine",
        )
        assert task.status == "pending"
        assert task.task_type == "midjourney"

        d = task_to_dict(task)
        assert d["action"] == "imagine"

    @pytest.mark.asyncio
    async def test_idempotent_create(self, db, seed_data):
        from app.core.task_service import create_task
        t1 = await create_task(db, "midjourney", "user-1", "key-1", idempotency_key="idem-1")
        t2 = await create_task(db, "midjourney", "user-1", "key-1", idempotency_key="idem-1")
        assert t1.id == t2.id  # 幂等

    @pytest.mark.asyncio
    async def test_update_and_get_task(self, db, seed_data):
        from app.core.task_service import create_task, update_task_status, get_task
        task = await create_task(db, "video", "user-1", "key-1")
        await update_task_status(db, task.id, "running", progress=50)

        fetched = await get_task(db, task.id, "user-1")
        assert fetched.status == "running"
        assert fetched.progress == 50

    @pytest.mark.asyncio
    async def test_cancel_task(self, db, seed_data):
        from app.core.task_service import create_task, cancel_task, get_task
        task = await create_task(db, "image_edit", "user-1", "key-1")
        ok = await cancel_task(db, task.id, "user-1")
        assert ok is True

        fetched = await get_task(db, task.id)
        assert fetched.status == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_completed_task_fails(self, db, seed_data):
        from app.core.task_service import create_task, update_task_status, cancel_task
        task = await create_task(db, "batch", "user-1", "key-1")
        await update_task_status(db, task.id, "success")
        ok = await cancel_task(db, task.id, "user-1")
        assert ok is False

    @pytest.mark.asyncio
    async def test_list_tasks(self, db, seed_data):
        from app.core.task_service import create_task, list_tasks
        for i in range(5):
            await create_task(db, "midjourney", "user-1", "key-1", action=f"action-{i}")

        tasks = await list_tasks(db, user_id="user-1", limit=3)
        assert len(tasks) == 3

        tasks_all = await list_tasks(db, user_id="user-1", task_type="midjourney")
        assert len(tasks_all) >= 5

    @pytest.mark.asyncio
    async def test_browser_local_video_task_metadata(self, db, seed_data):
        from app.core.task_service import create_task, task_to_dict

        task = await create_task(
            db,
            "video",
            "user-1",
            "key-1",
            request_body=json.dumps({
                "metadata": {
                    "playground_storage_policy": "browser_local",
                    "playground_run_id": "run-video-1",
                },
            }),
        )
        task.status = "success"
        task.result_url = "https://cdn.example.com/generated/video.mp4"
        await db.flush()

        data = task_to_dict(task)

        assert data["browser_local_storage"] is True
        assert data["playground_run_id"] == "run-video-1"
        assert data["storage_status"] == "浏览器本地"
        assert "浏览器可缓存" in data["result_diagnostic"]
        assert "平台仅保留上游外链" in data["result_diagnostic"]

    @pytest.mark.asyncio
    async def test_external_video_task_defaults_to_no_platform_cache(self, db, seed_data):
        from app.core import video_poller
        from app.core.task_service import create_task, task_to_dict

        task = await create_task(db, "video", "user-1", "key-1")
        task.status = "success"
        task.result_url = "https://cdn.example.com/generated/api-video.mp4"
        await db.flush()

        data = task_to_dict(task)

        assert data["browser_local_storage"] is False
        assert data["storage_status"] == "上游外链"
        assert data["result_expired_likely"] is True
        assert "上游外链" in data["result_diagnostic"]
        assert video_poller._task_needs_platform_cache(task) is False

    @pytest.mark.asyncio
    async def test_running_video_task_without_polling_shows_worker_diagnostic(self, db, seed_data):
        from app.config import now_shanghai
        from app.core.task_service import create_task, task_to_dict

        task = await create_task(db, "video", "user-1", "key-1")
        task.status = "running"
        task.upstream_task_id = "upstream-accepted"
        task.started_at = now_shanghai() - timedelta(minutes=3)
        task.last_polled_at = None
        await db.flush()

        data = task_to_dict(task)

        assert "后台处理暂未开始" in data["result_diagnostic"]
        assert "worker" in data["result_diagnostic"]

    @pytest.mark.asyncio
    async def test_media_task_capacity_counts_only_active_tasks(self, monkeypatch, db, seed_data):
        from app.config import get_settings
        from app.core.media_task_limits import check_media_task_capacity
        from app.core.task_service import create_task

        settings = get_settings()
        monkeypatch.setattr(settings, "MEDIA_RUNNING_TASK_LIMIT_USER", 2, raising=False)
        monkeypatch.setattr(settings, "MEDIA_RUNNING_TASK_LIMIT_ORG", 0, raising=False)
        monkeypatch.setattr(settings, "MEDIA_RUNNING_TASK_LIMIT_PLATFORM", 0, raising=False)

        pending = await create_task(db, "video", "user-1", "key-1")
        pending.status = "pending"
        running = await create_task(db, "image", "user-1", "key-1")
        running.status = "running"
        await db.flush()

        allowed, reason = await check_media_task_capacity(db, seed_data["key"])

        assert allowed is False
        assert "当前账号运行中的媒体任务已达上限" in reason

        pending.status = "success"
        await db.flush()

        allowed, reason = await check_media_task_capacity(db, seed_data["key"])

        assert allowed is True
        assert reason is None

    @pytest.mark.asyncio
    async def test_media_task_capacity_reads_system_config_limits(self, db, seed_data):
        from app.core.cache import config_cache
        from app.core.media_task_limits import check_media_task_capacity
        from app.core.task_service import create_task
        from app.models.config import SystemConfig

        config_cache.clear()
        try:
            db.add_all([
                SystemConfig(key="media_running_task_limit_user", value="1", description="test"),
                SystemConfig(key="media_running_task_limit_org", value="0", description="test"),
                SystemConfig(key="media_running_task_limit_platform", value="0", description="test"),
            ])
            running = await create_task(db, "video", "user-1", "key-1")
            running.status = "running"
            await db.flush()

            allowed, reason = await check_media_task_capacity(db, seed_data["key"])

            assert allowed is False
            assert "当前账号运行中的媒体任务已达上限（1/1）" in reason
        finally:
            config_cache.clear()

    @pytest.mark.asyncio
    async def test_media_submit_slot_reads_system_config_channel_limit(self, monkeypatch, db):
        from app.core.cache import config_cache
        from app.core.media_task_limits import acquire_media_submit_slot, release_media_submit_slot
        from app.models.config import SystemConfig

        class FakeRedis:
            def __init__(self):
                self.values = {}

            async def incr(self, key):
                self.values[key] = self.values.get(key, 0) + 1
                return self.values[key]

            async def expire(self, key, ttl):
                return True

            async def decr(self, key):
                self.values[key] = self.values.get(key, 0) - 1
                return self.values[key]

            async def set(self, key, value, ex=None):
                self.values[key] = int(value)
                return True

        config_cache.clear()
        redis = FakeRedis()
        monkeypatch.setattr("app.core.media_task_limits.get_redis", AsyncMock(return_value=redis), raising=False)
        try:
            db.add_all([
                SystemConfig(key="media_submit_concurrency_limit_binding", value="5", description="test"),
                SystemConfig(key="media_submit_concurrency_limit_channel", value="1", description="test"),
            ])
            await db.flush()

            channel = SimpleNamespace(id="ch-media", name="DMXAPI")
            first_binding = SimpleNamespace(id="binding-vidu-720p", upstream_model="viduq3-pro")
            second_binding = SimpleNamespace(id="binding-wan-t2v", upstream_model="wan2.6-t2v")

            first_acquired, first_slot, first_reason = await acquire_media_submit_slot(channel, first_binding, db=db)
            second_acquired, second_slot, second_reason = await acquire_media_submit_slot(channel, second_binding, db=db)

            assert first_acquired is True
            assert first_reason is None
            assert second_acquired is False
            assert second_slot is None
            assert "当前渠道提交中任务已达上限（1/1）" in second_reason
        finally:
            config_cache.clear()
            await release_media_submit_slot(first_slot if "first_slot" in locals() else None)

    @pytest.mark.asyncio
    async def test_admin_settings_accepts_media_runtime_configuration(self, db, seed_data):
        from app.api.admin.settings import get_settings_api, update_settings

        request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))

        response = await update_settings(
            {
                "media_running_task_limit_user": 4,
                "media_running_task_limit_org": 40,
                "media_running_task_limit_platform": 200,
                "media_submit_concurrency_limit_binding": 6,
                "media_submit_concurrency_limit_channel": 30,
                "media_submit_http_timeout_seconds": 25,
                "media_query_http_timeout_seconds": 25,
                "media_task_total_timeout_minutes": 11,
                "media_poll_task_timeout_seconds": 31,
                "media_poll_batch_size": 20,
            },
            request=request,
            db=db,
            user=seed_data["admin"],
        )

        settings_payload = await get_settings_api(db=db, _=seed_data["admin"])

        assert set(response["changed"]) >= {
            "media_running_task_limit_user",
            "media_running_task_limit_org",
            "media_running_task_limit_platform",
            "media_submit_concurrency_limit_binding",
            "media_submit_concurrency_limit_channel",
            "media_submit_http_timeout_seconds",
            "media_query_http_timeout_seconds",
            "media_task_total_timeout_minutes",
            "media_poll_task_timeout_seconds",
            "media_poll_batch_size",
        }
        assert settings_payload["media_running_task_limit_user"]["value"] == "4"
        assert settings_payload["media_query_http_timeout_seconds"]["value"] == "25"
        assert settings_payload["media_task_total_timeout_minutes"]["value"] == "11"
        assert settings_payload["media_poll_task_timeout_seconds"]["value"] == "31"

    @pytest.mark.asyncio
    async def test_media_timeout_helpers_read_system_config(self, db):
        from app.api.v1 import responses
        from app.core import video_poller
        from app.core.cache import config_cache
        from app.models.config import SystemConfig

        config_cache.clear()
        try:
            db.add_all([
                SystemConfig(key="media_submit_http_timeout_seconds", value="17", description="test"),
                SystemConfig(key="media_query_http_timeout_seconds", value="18", description="test"),
                SystemConfig(key="media_task_total_timeout_minutes", value="6", description="test"),
                SystemConfig(key="media_poll_task_timeout_seconds", value="7", description="test"),
                SystemConfig(key="media_poll_batch_size", value="8", description="test"),
            ])
            await db.flush()
            channel = SimpleNamespace(timeout_seconds=0)

            assert await responses._video_request_timeout_seconds(channel, "submit", db=db) == 17
            assert await responses._video_request_timeout_seconds(channel, "query", db=db) == 18
            assert await video_poller._task_timeout_minutes(db=db) == 6
            assert await video_poller._task_timeout_label(db=db) == "6 分钟"
            assert await video_poller._poll_task_timeout_seconds(db=db) == 7
            assert await video_poller._poll_task_batch_size(db=db) == 8
        finally:
            config_cache.clear()

    @pytest.mark.asyncio
    async def test_media_submit_slot_rejects_same_channel_binding_when_limit_reached(self, monkeypatch):
        from app.config import get_settings
        from app.core.media_task_limits import acquire_media_submit_slot, release_media_submit_slot

        class FakeRedis:
            def __init__(self):
                self.values = {}

            async def incr(self, key):
                self.values[key] = self.values.get(key, 0) + 1
                return self.values[key]

            async def expire(self, key, ttl):
                return True

            async def decr(self, key):
                self.values[key] = self.values.get(key, 0) - 1
                return self.values[key]

            async def set(self, key, value, ex=None):
                self.values[key] = int(value)
                return True

        settings = get_settings()
        redis = FakeRedis()
        monkeypatch.setattr(settings, "MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING", 1, raising=False)
        monkeypatch.setattr(settings, "MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL", 0, raising=False)
        monkeypatch.setattr("app.core.media_task_limits.get_redis", AsyncMock(return_value=redis), raising=False)

        channel = SimpleNamespace(id="ch-media", name="DMXAPI")
        binding = SimpleNamespace(id="binding-vidu-720p", upstream_model="viduq3-pro")

        acquired, slot, reason = await acquire_media_submit_slot(channel, binding)
        assert acquired is True

        acquired_again, second_slot, reason = await acquire_media_submit_slot(channel, binding)
        assert acquired_again is False
        assert second_slot is None
        assert "当前渠道模型提交中任务已达上限" in reason

        await release_media_submit_slot(slot)

        acquired_after_release, slot_after_release, reason = await acquire_media_submit_slot(channel, binding)
        assert acquired_after_release is True
        assert reason is None
        await release_media_submit_slot(slot_after_release)

    @pytest.mark.asyncio
    async def test_media_submit_slot_does_not_block_other_binding_on_same_channel(self, monkeypatch):
        from app.config import get_settings
        from app.core.media_task_limits import acquire_media_submit_slot, release_media_submit_slot

        class FakeRedis:
            def __init__(self):
                self.values = {}

            async def incr(self, key):
                self.values[key] = self.values.get(key, 0) + 1
                return self.values[key]

            async def expire(self, key, ttl):
                return True

            async def decr(self, key):
                self.values[key] = self.values.get(key, 0) - 1
                return self.values[key]

            async def set(self, key, value, ex=None):
                self.values[key] = int(value)
                return True

        settings = get_settings()
        redis = FakeRedis()
        monkeypatch.setattr(settings, "MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING", 1, raising=False)
        monkeypatch.setattr(settings, "MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL", 0, raising=False)
        monkeypatch.setattr("app.core.media_task_limits.get_redis", AsyncMock(return_value=redis), raising=False)

        channel = SimpleNamespace(id="ch-media", name="DMXAPI")
        first_binding = SimpleNamespace(id="binding-vidu-720p", upstream_model="viduq3-pro")
        second_binding = SimpleNamespace(id="binding-wan-t2v", upstream_model="wan2.6-t2v")

        first_acquired, first_slot, first_reason = await acquire_media_submit_slot(channel, first_binding)
        second_acquired, second_slot, second_reason = await acquire_media_submit_slot(channel, second_binding)

        assert first_acquired is True
        assert first_reason is None
        assert second_acquired is True
        assert second_reason is None

        await release_media_submit_slot(first_slot)
        await release_media_submit_slot(second_slot)

    @pytest.mark.asyncio
    async def test_media_submit_slot_rejects_channel_total_when_limit_reached(self, monkeypatch):
        from app.config import get_settings
        from app.core.media_task_limits import acquire_media_submit_slot, release_media_submit_slot

        class FakeRedis:
            def __init__(self):
                self.values = {}

            async def incr(self, key):
                self.values[key] = self.values.get(key, 0) + 1
                return self.values[key]

            async def expire(self, key, ttl):
                return True

            async def decr(self, key):
                self.values[key] = self.values.get(key, 0) - 1
                return self.values[key]

            async def set(self, key, value, ex=None):
                self.values[key] = int(value)
                return True

        settings = get_settings()
        redis = FakeRedis()
        monkeypatch.setattr(settings, "MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING", 5, raising=False)
        monkeypatch.setattr(settings, "MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL", 1, raising=False)
        monkeypatch.setattr("app.core.media_task_limits.get_redis", AsyncMock(return_value=redis), raising=False)

        channel = SimpleNamespace(id="ch-media", name="DMXAPI")
        first_binding = SimpleNamespace(id="binding-vidu-720p", upstream_model="viduq3-pro")
        second_binding = SimpleNamespace(id="binding-wan-t2v", upstream_model="wan2.6-t2v")

        first_acquired, first_slot, first_reason = await acquire_media_submit_slot(channel, first_binding)
        second_acquired, second_slot, second_reason = await acquire_media_submit_slot(channel, second_binding)

        assert first_acquired is True
        assert first_reason is None
        assert second_acquired is False
        assert second_slot is None
        assert "当前渠道提交中任务已达上限" in second_reason

        await release_media_submit_slot(first_slot)

    @pytest.mark.asyncio
    async def test_browser_local_video_proxy_streams_without_platform_cache(self, db, seed_data):
        from app.api.admin.tasks import proxy_browser_local_video
        from app.core.task_service import create_task

        class FakeUpstreamResponse:
            status_code = 200
            headers = {"content-type": "video/mp4", "content-length": "5"}

            def __init__(self):
                self.closed = False

            async def aiter_bytes(self):
                yield b"abc"
                yield b"de"

            async def aclose(self):
                self.closed = True

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.closed = False

            def build_request(self, method, url):
                assert method == "GET"
                assert url == "https://cdn.example.com/generated/video.mp4"
                return {"method": method, "url": url}

            async def send(self, request, stream=False):
                assert stream is True
                assert request["url"] == "https://cdn.example.com/generated/video.mp4"
                return FakeUpstreamResponse()

            async def aclose(self):
                self.closed = True

        task = await create_task(
            db,
            "video",
            "user-1",
            "key-1",
            request_body=json.dumps({
                "metadata": {
                    "playground_storage_policy": "browser_local",
                    "playground_run_id": "run-video-proxy",
                },
            }),
        )
        task.status = "success"
        task.result_url = "https://cdn.example.com/generated/video.mp4"
        await db.flush()

        with patch("app.api.admin.tasks.httpx.AsyncClient", FakeClient):
            response = await proxy_browser_local_video(task.id, db=db, user=seed_data["user"])
            body = b""
            async for chunk in response.body_iterator:
                body += chunk

        assert response.media_type == "video/mp4"
        assert response.headers["content-length"] == "5"
        assert body == b"abcde"


# ============================================================
# 7. 磁盘缓存体存储测试
# ============================================================

class TestBodyStorage:
    def test_memory_storage(self):
        from app.core.body_storage import create_body_storage
        data = b"hello world"
        storage = create_body_storage(data)
        assert not storage.is_on_disk
        assert storage.read() == data
        assert storage.size == len(data)
        assert storage.read_text() == "hello world"

    def test_disk_storage(self):
        from app.core.body_storage import create_body_storage, MEMORY_THRESHOLD
        # 创建超过阈值的数据
        data = b"x" * (MEMORY_THRESHOLD + 1)
        storage = create_body_storage(data)
        assert storage.is_on_disk
        assert storage.read() == data
        assert storage.size == len(data)
        storage.cleanup()

    @pytest.mark.asyncio
    async def test_cleanup(self):
        from app.core.body_storage import cleanup_disk_cache
        await cleanup_disk_cache()  # 不应报错


class TestVideoObjectStorageConfig:
    def test_loopback_minio_endpoint_is_flagged_in_container(self, monkeypatch):
        from app.core import object_storage

        settings = SimpleNamespace(
            VIDEO_STORAGE_BACKEND="minio",
            REQUIRE_VIDEO_STORAGE=False,
            MINIO_ENDPOINT="localhost:19000",
            MINIO_ACCESS_KEY="minioadmin",
            MINIO_SECRET_KEY="minioadmin",
            MINIO_BUCKET="ogllmapi-videos",
        )
        monkeypatch.setattr(object_storage, "get_settings", lambda: settings)
        monkeypatch.setattr(object_storage, "_running_in_container", lambda: True)

        issues = object_storage.video_storage_config_issues()

        assert any("Docker service name" in issue or "API container itself" in issue for issue in issues)

    def test_required_storage_rejects_local_backend(self, monkeypatch):
        from app.core import object_storage

        settings = SimpleNamespace(
            VIDEO_STORAGE_BACKEND="local",
            REQUIRE_VIDEO_STORAGE=True,
            MINIO_ENDPOINT="minio:9000",
            MINIO_ACCESS_KEY="minioadmin",
            MINIO_SECRET_KEY="minioadmin",
            MINIO_BUCKET="ogllmapi-videos",
        )
        monkeypatch.setattr(object_storage, "get_settings", lambda: settings)
        monkeypatch.setattr(object_storage, "_running_in_container", lambda: True)

        issues = object_storage.video_storage_config_issues()

        assert any("VIDEO_STORAGE_BACKEND" in issue for issue in issues)


# ============================================================
# 8. 定价同步测试
# ============================================================

class TestPricingSync:
    def test_default_pricing_lookup(self):
        from app.core.pricing_sync import get_default_pricing
        p = get_default_pricing("gpt-4o")
        assert p == (18.0, 72.0)

        p = get_default_pricing("gpt-4o-mini")
        assert p == (1.08, 4.32)

        p = get_default_pricing("unknown-model-xyz")
        assert p is None

    def test_prefix_match(self):
        from app.core.pricing_sync import get_default_pricing
        # gpt-4o-2024-01-01 应匹配 gpt-4o 前缀
        p = get_default_pricing("gpt-4o-2024-01-01")
        assert p is not None
        assert p[0] == 18.0

    @pytest.mark.asyncio
    async def test_sync_pricing(self, db, seed_data):
        from app.core.pricing_sync import sync_pricing
        from app.models.channel import ChannelModel
        from sqlalchemy import select

        # 将价格重置为 0
        result = await db.execute(select(ChannelModel).where(ChannelModel.id == "cm-1"))
        cm = result.scalar_one()
        cm.input_price = 0.0
        cm.output_price = 0.0
        await db.flush()

        info = await sync_pricing(db)
        assert info["updated"] >= 1

        await db.refresh(cm)
        assert cm.input_price == 18.0
        assert cm.output_price == 72.0

    @pytest.mark.asyncio
    async def test_channel_pricing_sync_preserves_manual_cost(self, db, monkeypatch):
        from app.core import pricing_sync
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="manual-price-sync-channel",
            name="人工成本渠道",
            provider="openai",
            base_url="https://example.test",
            api_key="test-key",
            pricing_sync_enabled=True,
        )
        model = ChannelModel(
            id="manual-price-sync-model",
            channel=channel,
            model_name="manual-model",
            upstream_model="manual-model",
            pricing_mode="token",
            input_price=1.23,
            output_price=4.56,
            price_source="manual",
        )
        db.add_all([channel, model])
        await db.flush()

        async def fake_fetch_upstream_pricing(*_args, **_kwargs):
            return {"manual-model": (99.0, 199.0, 0.0)}

        monkeypatch.setattr(pricing_sync, "fetch_upstream_pricing", fake_fetch_upstream_pricing)

        result = await pricing_sync.sync_channel_pricing(db, channel)

        assert result["updated"] == 0
        assert result["skipped"] == 1
        assert model.input_price == 1.23
        assert model.output_price == 4.56
        assert model.price_source == "manual"


class TestBillingStrategy:
    def test_calculate_cost_uses_sale_cost_reference_fields(self):
        from app.core.billing import calculate_cost

        model = SimpleNamespace(
            pricing_mode="token",
            cost_input=1.0,
            cost_output=4.0,
            cost_cache_creation=1.5,
            cost_cache_read=0.2,
            sale_input=2.0,
            sale_output=8.0,
            sale_cache_creation=2.5,
            sale_cache_read=0.3,
            cap_input=0.0,
            cap_output=6.0,
            cap_cache_creation=0.0,
            cap_cache_read=0.0,
        )

        cost, charge = calculate_cost(
            model,
            prompt_tokens=1000,
            completion_tokens=500,
            cache_creation_tokens=100,
            cache_read_tokens=200,
        )

        assert round(cost, 6) == 0.00289
        assert round(charge, 6) == 0.00571

    def test_second_billing_allows_sale_above_factory_reference(self):
        from app.core.billing import calculate_cost

        model = SimpleNamespace(
            pricing_mode="second",
            cost_per_second=0.625,
            sale_per_second=0.8125,
            cap_per_second=0.625,
        )

        cost, charge = calculate_cost(
            model,
            prompt_tokens=0,
            completion_tokens=0,
            billed_seconds=5,
        )

        assert cost == 3.125
        assert charge == 4.0625

    @pytest.mark.asyncio
    async def test_record_usage_snapshot_and_skip_second_balance_charge(self, db, seed_data):
        from sqlalchemy import select
        from app.core.billing import record_usage
        from app.models.api_key import ApiKey
        from app.models.organization import Organization

        api_key = (await db.execute(select(ApiKey).where(ApiKey.id == "key-1"))).scalar_one()
        org_before = (await db.execute(select(Organization).where(Organization.id == "org-1"))).scalar_one().balance

        model = SimpleNamespace(
            channel_id="channel-1",
            model_name="video-test",
            upstream_model="video-test-upstream",
            pricing_mode="second",
            markup_ratio=1.2,
            cost_input=0.0,
            cost_output=0.0,
            cost_cache_creation=0.0,
            cost_cache_read=0.0,
            cost_per_request=0.0,
            cost_per_second=0.4,
            cap_input=0.0,
            cap_output=0.0,
            cap_cache_creation=0.0,
            cap_cache_read=0.0,
            cap_per_request=0.0,
            cap_per_second=0.8,
            sale_input=0.0,
            sale_output=0.0,
            sale_cache_creation=0.0,
            sale_cache_read=0.0,
            sale_per_request=0.0,
            sale_per_second=0.6,
        )

        log = await record_usage(
            db=db,
            api_key=api_key,
            channel_model=model,
            request_id="req-billing-1",
            request_type="video",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=1200,
            is_stream=False,
            billed_seconds=5,
            apply_balance_charge=False,
        )
        await db.flush()

        org_after = (await db.execute(select(Organization).where(Organization.id == "org-1"))).scalar_one().balance

        assert log.billing_unit == "second"
        assert log.charge == 3.0
        assert log.cost == 2.0
        assert log.billed_seconds == 5
        assert log.pricing_mode_snapshot == "second"
        assert log.sale_per_second_snapshot == 0.6
        assert log.cost_per_second_snapshot == 0.4
        assert org_after == org_before

    @pytest.mark.asyncio
    async def test_record_usage_error_status_does_not_charge_balance(self, db, seed_data):
        from sqlalchemy import select
        from app.core.billing import record_usage
        from app.models.api_key import ApiKey
        from app.models.organization import Organization

        api_key = (await db.execute(select(ApiKey).where(ApiKey.id == "key-1"))).scalar_one()
        org_before = (await db.execute(select(Organization).where(Organization.id == "org-1"))).scalar_one().balance

        model = SimpleNamespace(
            channel_id="channel-1",
            model_name="image-test",
            upstream_model="image-test-upstream",
            pricing_mode="request",
            markup_ratio=1.0,
            cost_input=0.0,
            cost_output=0.0,
            cost_cache_creation=0.0,
            cost_cache_read=0.0,
            cost_per_request=0.2,
            cost_per_second=0.0,
            cap_input=0.0,
            cap_output=0.0,
            cap_cache_creation=0.0,
            cap_cache_read=0.0,
            cap_per_request=0.0,
            cap_per_second=0.0,
            sale_input=0.0,
            sale_output=0.0,
            sale_cache_creation=0.0,
            sale_cache_read=0.0,
            sale_per_request=0.5,
            sale_per_second=0.0,
        )

        log = await record_usage(
            db=db,
            api_key=api_key,
            channel_model=model,
            request_id="req-billing-error",
            request_type="image",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=1200,
            is_stream=False,
            status="error",
            billed_requests=1,
        )
        await db.flush()

        org_after = (await db.execute(select(Organization).where(Organization.id == "org-1"))).scalar_one().balance

        assert log.billing_unit == "request"
        assert log.billed_requests == 0
        assert log.charge == 0.0
        assert log.charge_source == "free"
        assert org_after == org_before

    @pytest.mark.asyncio
    async def test_record_usage_direct_balance_charge_creates_adjustment(self, db, seed_data):
        from sqlalchemy import select
        from app.core.billing import record_usage
        from app.models.api_key import ApiKey
        from app.models.balance_adjustment import BalanceAdjustment
        from app.models.organization import Organization

        api_key = (await db.execute(select(ApiKey).where(ApiKey.id == "key-1"))).scalar_one()
        org_before = (await db.execute(select(Organization).where(Organization.id == "org-1"))).scalar_one().balance

        model = SimpleNamespace(
            channel_id="channel-1",
            model_name="direct-billing-test",
            upstream_model="direct-billing-test-upstream",
            pricing_mode="request",
            markup_ratio=1.0,
            cost_input=0.0,
            cost_output=0.0,
            cost_cache_creation=0.0,
            cost_cache_read=0.0,
            cost_per_request=0.2,
            cost_per_second=0.0,
            cap_input=0.0,
            cap_output=0.0,
            cap_cache_creation=0.0,
            cap_cache_read=0.0,
            cap_per_request=0.0,
            cap_per_second=0.0,
            sale_input=0.0,
            sale_output=0.0,
            sale_cache_creation=0.0,
            sale_cache_read=0.0,
            sale_per_request=0.5,
            sale_per_second=0.0,
        )

        log = await record_usage(
            db=db,
            api_key=api_key,
            channel_model=model,
            request_id="req-direct-billing",
            request_type="chat",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=1200,
            is_stream=False,
            billed_requests=1,
        )
        await db.flush()

        org_after = (await db.execute(select(Organization).where(Organization.id == "org-1"))).scalar_one().balance
        adjustment = (
            await db.execute(
                select(BalanceAdjustment).where(BalanceAdjustment.request_id == "req-direct-billing")
            )
        ).scalar_one()

        assert log.charge == 0.5
        assert round(org_before - org_after, 6) == log.charge
        assert adjustment.adjustment_type == "usage_charge"
        assert adjustment.direction == "debit"
        assert adjustment.amount == log.charge


# ============================================================
# 9. 渠道路由(带缓存 + Redis 并发)测试
# ============================================================

class TestChannelRouter:
    @pytest.mark.asyncio
    async def test_select_channel(self, db, seed_data):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        channel_cache.clear()

        with patch("app.core.router._redis_incr_concurrency", new_callable=AsyncMock, return_value=1):
            result = await ChannelRouter.select_channel(db, "gpt-4o")
            assert result is not None
            ch, cm = result
            assert cm.model_name == "gpt-4o"
            # 应该选择 fallback_priority=0 的渠道
            assert cm.fallback_priority == 0

    @pytest.mark.asyncio
    async def test_select_channel_does_not_block_on_failed_probe_status(self, db, seed_data):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        from app.models.channel import ChannelModel
        from sqlalchemy import select
        channel_cache.clear()

        seed_data["channel"].status = "active"
        cm = (await db.execute(
            select(ChannelModel).where(ChannelModel.id == "cm-1")
        )).scalar_one()
        cm.test_status = "error"
        cm.test_error = "上游响应超时"
        await db.flush()

        with patch("app.core.router._redis_incr_concurrency", new_callable=AsyncMock, return_value=1):
            result = await ChannelRouter.select_channel(db, "gpt-4o")

        assert result is not None
        ch, selected = result
        assert ch.id == "ch-1"
        assert selected.id == cm.id

    @pytest.mark.asyncio
    async def test_published_provider_does_not_block_on_failed_channel_probe_status(self, db, seed_data):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        from app.models.channel import ChannelModel
        from app.models.published_model import PublishedModel, ModelProvider
        from sqlalchemy import select

        channel_cache.clear()
        pm = PublishedModel(
            id="pm-qwen",
            model_id="qwen3.6-35b-a3b",
            display_name="Qwen3.6 35B",
            category="chat",
            is_published=True,
            test_status="failed",
            test_error="上游响应超时",
        )
        provider = ModelProvider(
            id="mp-qwen",
            published_model_id="pm-qwen",
            channel_id="ch-1",
            upstream_model="gpt-4o",
            priority=0,
            is_active=True,
        )
        cm = (await db.execute(
            select(ChannelModel).where(ChannelModel.id == "cm-1")
        )).scalar_one()
        cm.test_status = "error"
        cm.test_error = "历史检测失败"
        db.add_all([pm, provider])
        await db.flush()

        with patch("app.core.router._redis_incr_concurrency", new_callable=AsyncMock, return_value=1):
            result = await ChannelRouter.select_channel(db, "qwen3.6-35b-a3b")

        assert result is not None
        ch, selected = result
        assert ch.id == "ch-1"
        assert selected.id == "mp-qwen"

    @pytest.mark.asyncio
    async def test_select_with_exclude(self, db, seed_data):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        channel_cache.clear()

        with patch("app.core.router._redis_incr_concurrency", new_callable=AsyncMock, return_value=1):
            result = await ChannelRouter.select_channel(db, "gpt-4o", exclude_channel_ids=["ch-1"])
            assert result is not None
            ch, cm = result
            assert ch.id == "ch-2"  # 排除 ch-1 后应选择 ch-2

    @pytest.mark.asyncio
    async def test_channel_cache_hit(self, db, seed_data):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        channel_cache.clear()

        with patch("app.core.router._redis_incr_concurrency", new_callable=AsyncMock, return_value=1):
            # 第一次查询
            await ChannelRouter.select_channel(db, "gpt-4o")
            # 缓存应存在
            assert channel_cache.get("channels:gpt-4o") is not None

    @pytest.mark.asyncio
    async def test_no_available_channel(self, db, seed_data):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        channel_cache.clear()

        result = await ChannelRouter.select_channel(db, "nonexistent-model")
        assert result is None

    @pytest.mark.asyncio
    async def test_all_channels_unavailable_marks_published_model_without_single_failure_side_effect(
        self,
        monkeypatch,
        db,
    ):
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
        from app.core import model_availability
        from app.models.published_model import PublishedModel

        session_factory = async_sessionmaker(db.bind, class_=AsyncSession, expire_on_commit=False)
        monkeypatch.setattr(model_availability, "async_session", session_factory)

        pm = PublishedModel(
            id="pm-unavailable-runtime",
            model_id="long-image-task",
            category="image",
            is_published=True,
            test_status="ok",
        )
        db.add(pm)
        await db.commit()

        await model_availability.mark_model_runtime_unavailable(db, "long-image-task", "单渠道超时")
        await db.refresh(pm)
        assert pm.test_status == "ok"

        await model_availability.mark_model_all_channels_unavailable(db, "long-image-task", "所有渠道均不可用")
        await db.refresh(pm)
        assert pm.test_status == "failed"
        assert pm.test_error == "所有渠道均不可用"
        assert pm.tested_at is not None

    @pytest.mark.asyncio
    async def test_report_failure_marks_down(self, db, seed_data):
        from app.core.router import ChannelRouter
        ch = seed_data["channel"]
        ch.consecutive_failures = 2
        ch.max_failures = 3

        with patch("app.core.router._redis_decr_concurrency", new_callable=AsyncMock):
            with patch("app.core.alerts.send_channel_down_alert", new_callable=AsyncMock):
                await ChannelRouter.report_failure(db, ch)
                assert ch.status == "down"

    @pytest.mark.asyncio
    async def test_auto_recovery_restores_down_market_channel(self, db, seed_data):
        from app.core import model_recovery
        from app.core.model_recovery import recover_unavailable_market_models
        from app.models.published_model import PublishedModel, ModelProvider

        model_recovery._RECOVERY_BACKOFF_UNTIL.clear()
        model_recovery._RECOVERY_FAILURES.clear()

        ch = seed_data["channel"]
        ch.status = "down"
        ch.consecutive_failures = 3
        pm = PublishedModel(
            id="pm-recover",
            model_id="recover-gpt",
            category="chat",
            is_published=True,
            test_status="failed",
            test_error="历史检测失败",
        )
        provider = ModelProvider(
            id="mp-recover",
            published_model_id="pm-recover",
            channel_id="ch-1",
            upstream_model="gpt-4o",
            priority=0,
            is_active=True,
        )
        db.add_all([pm, provider])
        await db.flush()

        fake_provider = SimpleNamespace(
            timeout=None,
            chat_completions=AsyncMock(
                return_value={
                    "choices": [
                        {"message": {"content": "hello"}, "finish_reason": "stop"}
                    ]
                }
            ),
        )

        with patch("app.core.model_recovery.get_provider", return_value=fake_provider):
            result = await recover_unavailable_market_models(db, batch_size=20, concurrency=1)

        assert result["checked"] == 1
        assert result["recovered"] == 1
        assert result["failed"] == 0
        assert ch.status == "active"
        assert ch.consecutive_failures == 0
        assert pm.test_status == "ok"
        assert pm.test_error is None
        fake_provider.chat_completions.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_auto_recovery_skips_media_only_channel_by_default(self, db, seed_data):
        from app.core import model_recovery
        from app.core.model_recovery import recover_unavailable_market_models
        from app.models.channel import Channel, ChannelModel
        from app.models.published_model import PublishedModel, ModelProvider

        model_recovery._RECOVERY_BACKOFF_UNTIL.clear()
        model_recovery._RECOVERY_FAILURES.clear()

        ch = Channel(
            id="ch-image",
            name="Image Only",
            provider="openai",
            base_url="https://images.example.com/v1",
            api_key="sk-image",
            status="down",
            consecutive_failures=3,
        )
        cm = ChannelModel(
            id="cm-image",
            channel_id="ch-image",
            model_name="image-test",
            upstream_model="gpt-image-1",
            endpoint_type="images_generations",
            is_active=True,
        )
        pm = PublishedModel(
            id="pm-image",
            model_id="image-test",
            category="image",
            is_published=True,
            test_status="failed",
        )
        provider = ModelProvider(
            id="mp-image",
            published_model_id="pm-image",
            channel_id="ch-image",
            upstream_model="gpt-image-1",
            endpoint_type="images_generations",
            is_active=True,
        )
        db.add_all([ch, cm, pm, provider])
        await db.flush()

        with patch("app.core.model_recovery.get_provider") as get_provider_mock:
            result = await recover_unavailable_market_models(
                db,
                batch_size=20,
                concurrency=1,
                exact_media_probe=False,
            )

        assert result["unavailable"] == 1
        assert result["checked"] == 0
        assert result["skipped"] == 1
        assert ch.status == "down"
        get_provider_mock.assert_not_called()


# ============================================================
# 10. 计费系统测试
# ============================================================

class TestBilling:
    def test_calculate_cost(self):
        from app.core.billing import calculate_cost
        from app.models.channel import ChannelModel
        cm = ChannelModel(input_price=2.5, output_price=10.0)
        cost_usd, charge_cny = calculate_cost(cm, 1000, 500)
        assert cost_usd > 0
        assert charge_cny > cost_usd  # 有加价

    @pytest.mark.asyncio
    async def test_is_log_request_body_enabled_cached(self):
        from app.core.billing import is_log_request_body_enabled
        from app.core.cache import config_cache
        config_cache.set("log_request_body", True)
        result = await is_log_request_body_enabled()
        assert result is True
        config_cache.delete("log_request_body")


# ============================================================
# 11. HTTP 连接池测试
# ============================================================

class TestHTTPPool:
    @pytest.mark.asyncio
    async def test_get_client_returns_same_instance(self):
        from app.core import http_pool
        http_pool._clients.clear()

        c1 = await http_pool.get_client("https://api.openai.com")
        c2 = await http_pool.get_client("https://api.openai.com")
        assert c1 is c2  # 同一实例

        c3 = await http_pool.get_client("https://other.api.com")
        assert c3 is not c1  # 不同 base_url

        await http_pool.close_all()

    @pytest.mark.asyncio
    async def test_close_all(self):
        from app.core import http_pool
        http_pool._clients.clear()
        await http_pool.get_client("https://test.com")
        assert len(http_pool._clients) == 1
        await http_pool.close_all()
        assert len(http_pool._clients) == 0


# ============================================================
# 12. Responses API 格式转换测试
# ============================================================

class TestResponsesAPI:
    def test_responses_to_chat_body(self):
        from app.api.v1.responses import _responses_to_chat_body
        body = {
            "model": "gpt-4o",
            "instructions": "You are a helpful assistant.",
            "input": "Hello!",
            "temperature": 0.7,
            "max_output_tokens": 1000,
        }
        chat = _responses_to_chat_body(body)
        assert chat["model"] == "gpt-4o"
        assert len(chat["messages"]) == 2
        assert chat["messages"][0]["role"] == "system"
        assert chat["messages"][1]["content"] == "Hello!"
        assert chat["temperature"] == 0.7
        assert chat["max_tokens"] == 1000

    def test_responses_to_chat_body_list_input(self):
        from app.api.v1.responses import _responses_to_chat_body
        body = {
            "model": "gpt-4o",
            "input": [
                {"role": "user", "content": "Hi"},
                {"role": "assistant", "content": "Hello!"},
                {"role": "user", "content": "How are you?"},
            ],
        }
        chat = _responses_to_chat_body(body)
        assert len(chat["messages"]) == 3

    def test_chat_response_to_responses(self):
        from app.api.v1.responses import _chat_response_to_responses
        chat_result = {
            "choices": [{"message": {"role": "assistant", "content": "Hello!"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            "model": "gpt-4o",
        }
        resp = _chat_response_to_responses(chat_result, "resp-123")
        assert resp["id"] == "resp-123"
        assert resp["object"] == "response"
        assert resp["status"] == "completed"
        assert len(resp["output"]) == 1
        assert resp["output"][0]["type"] == "message"
        assert resp["usage"]["input_tokens"] == 10

    def test_responses_image_payload_honors_watermark_toggle(self):
        from types import SimpleNamespace
        from app.providers.openai_provider import OpenAIProvider

        provider = OpenAIProvider(
            SimpleNamespace(base_url="https://example.invalid", api_key="test-key", timeout_seconds=30),
            SimpleNamespace(upstream_model="wan-image", endpoint_type="responses"),
        )

        default_payload = provider._build_responses_image_body({"prompt": "cat", "size": "1024x1024"})
        disabled_payload = provider._build_responses_image_body({
            "prompt": "cat",
            "size": "1024x1024",
            "watermark": False,
        })

        assert default_payload["parameters"]["watermark"] is True
        assert disabled_payload["parameters"]["watermark"] is False

    def test_seedream_detection_uses_responses_image_endpoint(self):
        from app.api.admin.published_models import _guess_category
        from app.core.model_protocols import infer_endpoint_type, infer_protocol_profile

        category = _guess_category("doubao-seedream-5.0-lite")

        assert category == "image"
        assert infer_endpoint_type("doubao-seedream-5.0-lite", category) == "responses"
        assert infer_protocol_profile("doubao-seedream-5.0-lite", category, "responses") == "dmx_responses_image"

    def test_seedream_probe_payload_matches_dmx_responses_format(self):
        from app.api.admin.published_models import _build_responses_image_test_payload

        payload = _build_responses_image_test_payload("doubao-seedream-5.0-lite")

        assert payload["model"] == "doubao-seedream-5.0-lite"
        assert payload["input"] == "a cute cat sitting on a chair"
        assert payload["size"] == "2K"
        assert payload["stream"] is False
        assert payload["output_format"] == "png"
        assert payload["response_format"] == "url"
        assert payload["watermark"] is False
        assert "parameters" not in payload

    def test_seedream_provider_body_matches_dmx_responses_format(self):
        from types import SimpleNamespace
        from app.providers.openai_provider import OpenAIProvider

        provider = OpenAIProvider(
            SimpleNamespace(base_url="https://example.invalid", api_key="test-key", timeout_seconds=30),
            SimpleNamespace(upstream_model="doubao-seedream-5.0-lite", endpoint_type="responses"),
        )

        payload = provider._build_responses_image_body({
            "prompt": "cat",
            "watermark": False,
        })

        assert payload == {
            "model": "doubao-seedream-5.0-lite",
            "input": "cat",
            "size": "2K",
            "stream": False,
            "output_format": "png",
            "response_format": "url",
            "watermark": False,
        }

    @pytest.mark.asyncio
    async def test_seedream_responses_image_generations_extracts_markdown_urls(self):
        from types import SimpleNamespace
        from app.providers.openai_provider import OpenAIProvider

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "output": [
                        {
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": (
                                        "![Image 1](https://example.com/a.png)\n"
                                        "![Image 2](https://example.com/b.jpg)"
                                    ),
                                }
                            ]
                        }
                    ],
                    "usage": {"total_tokens": 10},
                    "request_id": "req-1",
                }

        class FakeClient:
            async def post(self, *args, **kwargs):
                return FakeResponse()

        provider = OpenAIProvider(
            SimpleNamespace(base_url="https://example.invalid", api_key="test-key", timeout_seconds=30),
            SimpleNamespace(upstream_model="doubao-seedream-5.0-lite", endpoint_type="responses"),
        )
        provider._get_client = AsyncMock(return_value=FakeClient())

        result = await provider._responses_image_generations({"prompt": "cat"})

        assert result["data"] == [
            {"url": "https://example.com/a.png"},
            {"url": "https://example.com/b.jpg"},
        ]

    def test_build_video_request_sora(self):
        from app.api.v1.responses import _build_video_request

        body = {
            "model": "sora-video",
            "input": {"prompt": "make a short video"},
            "parameters": {"size": "1280*720", "duration": 6},
        }
        payload = _build_video_request(body, "sora-video")
        assert payload["model"] == "sora-video"
        assert payload["input"][0]["type"] == "message"
        assert payload["input"][0]["content"] == "make a short video"
        assert payload["duration"] == 6

    def test_build_video_request_default(self):
        from app.api.v1.responses import _build_video_request

        body = {
            "model": "doubao-seedance-1-5-pro-responses",
            "input": {"prompt": "make a short video"},
            "parameters": {"duration": 5, "watermark": False},
        }
        payload = _build_video_request(body, "doubao-seedance-1-5-pro-responses")
        assert payload["model"] == "doubao-seedance-1-5-pro-responses"
        assert payload["input"][0]["type"] == "text"
        assert payload["input"][0]["text"] == "make a short video"
        assert payload["duration"] == 5

    def test_build_seedance_20_request_preserves_reference_media(self):
        from app.api.v1.responses import _build_video_request

        body = {
            "model": "doubao-seedance-2-0-260128",
            "input": [
                {"type": "text", "text": "将[视频1]中的礼盒替换成[图1]中的产品"},
                {
                    "type": "image_url",
                    "image_url": {"url": "https://example.com/ref.png"},
                    "role": "reference_image",
                },
                {
                    "type": "video_url",
                    "video_url": {"url": "https://example.com/ref.mp4"},
                    "role": "reference_video",
                },
            ],
            "parameters": {
                "duration": 12,
                "resolution": "1080p",
                "ratio": "adaptive",
                "generate_audio": False,
                "watermark": True,
            },
        }
        payload = _build_video_request(body, "doubao-seedance-2-0-260128")

        assert payload["model"] == "doubao-seedance-2-0-260128"
        assert payload["input"][0]["text"] == "将[视频1]中的礼盒替换成[图1]中的产品"
        assert payload["input"][1] == {
            "type": "image_url",
            "image_url": {"url": "https://example.com/ref.png"},
            "role": "reference_image",
        }
        assert payload["input"][2] == {
            "type": "video_url",
            "video_url": {"url": "https://example.com/ref.mp4"},
            "role": "reference_video",
        }
        assert payload["duration"] == 12
        assert payload["resolution"] == "1080p"
        assert payload["ratio"] == "adaptive"
        assert payload["generate_audio"] is False
        assert payload["watermark"] is True

    def test_seedance_20_uses_standard_seedance_duration_range(self):
        from fastapi import HTTPException
        from app.api.v1.responses import _validate_video_submit

        _validate_video_submit(
            {"parameters": {"duration": 15}},
            "doubao-seedance-2-0-260128",
        )
        _validate_video_submit(
            {"parameters": {"duration": -1}},
            "doubao-seedance-2-0-260128",
        )
        with pytest.raises(HTTPException):
            _validate_video_submit(
                {"parameters": {"duration": 16}},
                "doubao-seedance-2-0-260128",
            )
        with pytest.raises(HTTPException):
            _validate_video_submit(
                {"parameters": {"duration": 6, "resolution": "1080p"}},
                "doubao-seedance-2-0-fast-260128",
            )

    def test_seedance_20_query_json_extracts_nested_video_url(self):
        from app.api.v1.responses import _extract_seedance_video_url
        from app.core.video_poller import _extract_seedance_video_url as poller_extract

        payload = json.dumps({
            "output": [{
                "content": [{
                    "text": json.dumps({
                        "content": {
                            "video_url": "https://example.com/seedance.mp4?X-Tos-Date=1\\u0026X-Tos-Expires=2"
                        },
                        "status": "succeeded",
                    })
                }]
            }]
        })

        assert _extract_seedance_video_url(payload) == "https://example.com/seedance.mp4?X-Tos-Date=1&X-Tos-Expires=2"
        assert poller_extract(payload) == "https://example.com/seedance.mp4?X-Tos-Date=1&X-Tos-Expires=2"

    def test_vidu_get_sse_extracts_completion_video_url(self):
        from app.api.v1.responses import _extract_seedance_video_url
        from app.core.video_poller import _extract_seedance_video_url as poller_extract

        payload = (
            'event: response.output_text.done\n'
            'data: {"type":"response.output_text.done","text":"✅ 视频生成完成！\\n任务ID: 123\\n视频URL: https://example.com/vidu-final.mp4?token=a\\u0026expires=1\\n封面URL: https://example.com/cover.jpeg"}\n\n'
            'data: [DONE]\n'
        )

        expected = "https://example.com/vidu-final.mp4?token=a&expires=1"
        assert _extract_seedance_video_url(payload) == expected
        assert poller_extract(payload) == expected

    def test_happyhorse_model_uses_generic_video_request(self):
        from app.api.v1.responses import _build_video_request

        body = {
            "model": "happyhorse-1.0-video-edit-15s",
            "input": [{
                "prompt": "让视频中的角色穿上参考图里的条纹毛衣",
                "media": [
                    {"type": "video", "url": "https://example.com/source.mp4"},
                    {"type": "reference_image", "url": "https://example.com/ref.webp"},
                ],
            }],
            "parameters": {
                "resolution": "720p",
                "audio_setting": "origin",
                "watermark": False,
                "seed": 11,
            },
        }
        payload = _build_video_request(body, "happyhorse-1.0-video-edit-15s")

        assert payload["model"] == "happyhorse-1.0-video-edit-15s"
        assert payload["input"] == [{"type": "text", "text": "让视频中的角色穿上参考图里的条纹毛衣"}]
        assert "media" not in payload["input"][0]
        assert payload["resolution"] == "720p"
        assert payload["audio_setting"] == "origin"
        assert payload["watermark"] is False
        assert payload["seed"] == 11

    def test_happyhorse_no_longer_requires_source_video(self):
        from app.api.v1.responses import _base_model_for_get, _validate_video_submit

        _validate_video_submit(
            {
                "input": [{
                    "prompt": "编辑视频",
                    "media": [{"type": "reference_image", "url": "https://example.com/ref.png"}],
                }]
            },
            "happyhorse-1.0-video-edit-15s",
        )
        assert _base_model_for_get("happyhorse-get") == "happyhorse"

    def test_video_publish_probe_payload_is_generic(self):
        from app.api.admin.published_models import _build_video_test_payload

        payload = _build_video_test_payload("happyhorse-1.0-video-edit-15s")

        assert payload["model"] == "happyhorse-1.0-video-edit-15s"
        assert payload["input"][0]["type"] == "text"
        assert payload["input"][0]["text"]
        assert "media" not in payload["input"][0]

    def test_video_publish_probe_payload_uses_dmx_vidu_request_shape(self):
        from app.api.admin.published_models import _build_video_test_payload

        payload = _build_video_test_payload("viduq3-pro", "dmx_vidu_text2video")

        assert payload["model"] == "viduq3-pro"
        assert payload["input"] == "A short cinematic test video of a cat walking forward"
        assert payload["duration"] == 5
        assert payload["resolution"] == "720p"
        assert "parameters" not in payload

    def test_video_poller_uses_generic_get_models_for_removed_compat(self):
        from app.core.video_poller import _get_query_model_for_video_model

        assert _get_query_model_for_video_model("happyhorse-1.0-video-edit-15s") == "happyhorse-1.0-video-edit-get"
        assert _get_query_model_for_video_model("doubao-seedance-2-0-260128") == "seedance-2-0-get"
        assert _get_query_model_for_video_model("doubao-seedance-1-5-pro") == "seedance-get"
        assert _get_query_model_for_video_model("viduq3-pro-textTovideo-720p") == "vidu-get"

    def test_extract_upstream_error_detail_prefers_error_message(self):
        from app.api.v1.responses import _extract_upstream_error_detail

        class MockResp:
            status_code = 500
            text = "Internal Server Error"

            @staticmethod
            def json():
                return {"error": {"message": "duration out of range"}}

        assert _extract_upstream_error_detail(MockResp()) == "duration out of range"

    def test_video_submit_rejects_local_file_media_urls(self):
        from fastapi import HTTPException
        from app.api.v1.responses import _validate_video_submit

        with pytest.raises(HTTPException) as exc_info:
            _validate_video_submit(
                {
                    "input": [{
                        "prompt": "编辑视频",
                        "media": [{"type": "video", "url": "file:///Users/damon/Downloads/test.mp4"}],
                    }]
                },
                "happyhorse-1.0-video-edit-15s",
            )

        assert exc_info.value.status_code == 400
        assert "本地" in exc_info.value.detail

    def test_extract_media_upload_result_from_paiwo_payloads(self):
        from app.api.v1.responses import _extract_media_upload_result

        video = _extract_media_upload_result({
            "ErrCode": 0,
            "Resp": {"media_id": 397173518038512, "media_type": "video", "url": "https://media.example/video.mp4"},
        }, "video")
        image = _extract_media_upload_result({
            "ErrCode": 0,
            "Resp": {"img_id": 177602101, "img_url": "https://media.example/image.jpg"},
        }, "image")

        assert video["url"] == "https://media.example/video.mp4"
        assert video["media_id"] == "397173518038512"
        assert image["url"] == "https://media.example/image.jpg"
        assert image["media_id"] == "177602101"


# ============================================================
# 13. 模型别名缓存测试
# ============================================================

class TestModelAliasCache:
    @pytest.mark.asyncio
    async def test_resolve_alias_cached(self, db, seed_data):
        from app.api.admin.model_aliases import resolve_model_alias
        from app.core.cache import alias_cache
        alias_cache.clear()

        # 第一次查询(走 DB)
        result = await resolve_model_alias(db, "gpt4")
        assert result == "gpt-4o"

        # 第二次查询应走缓存
        assert alias_cache.get("alias:gpt4") == "gpt-4o"

    @pytest.mark.asyncio
    async def test_resolve_nonexistent_alias(self, db, seed_data):
        from app.api.admin.model_aliases import resolve_model_alias
        from app.core.cache import alias_cache
        alias_cache.clear()

        result = await resolve_model_alias(db, "unknown-model")
        assert result == "unknown-model"  # 返回原始名称


# ============================================================
# 14. 用户分组测试
# ============================================================

class TestUserGroup:
    def test_user_has_group_field(self, seed_data):
        admin = seed_data["admin"]
        user = seed_data["user"]
        assert admin.group == "unlimited"
        assert user.group == "basic"

    def test_group_rate_limits(self):
        from app.core.token_bucket import get_group_rate_limit
        assert get_group_rate_limit("free") == (10, 1.0)
        assert get_group_rate_limit("pro") == (120, 5.0)
        assert get_group_rate_limit("nonexistent") == (30, 2.0)  # 默认 basic


# ============================================================
# 15. 模型定价预设完整性测试
# ============================================================

class TestPricingDefaults:
    def test_all_major_models_have_pricing(self):
        from app.core.pricing_sync import get_default_pricing
        models = [
            "gpt-4o", "gpt-4o-mini", "gpt-3.5-turbo",
            "claude-opus-4", "claude-sonnet-4", "claude-3.5-sonnet",
            "gemini-2.0-flash", "gemini-2.5-pro",
            "deepseek-chat", "deepseek-reasoner",
        ]
        for m in models:
            p = get_default_pricing(m)
            assert p is not None, f"Missing pricing for {m}"
            assert p[0] >= 0 and p[1] >= 0


# ============================================================
# 16. 订阅模型完整性测试
# ============================================================

class TestSubscriptionModel:
    @pytest.mark.asyncio
    async def test_plan_fields(self, db, seed_data):
        from sqlalchemy import select
        from app.models.subscription import SubscriptionPlan
        result = await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.id == "plan-basic"))
        plan = result.scalar_one()
        assert plan.name == "基础版"
        assert plan.price == 29.9
        assert plan.quota_tokens == 1000000
        assert plan.user_group == "basic"

    @pytest.mark.asyncio
    async def test_subscription_order(self, db, seed_data):
        from app.models.subscription import SubscriptionOrder
        order = SubscriptionOrder(
            id=str(uuid.uuid4()), order_no="SUB-TEST-001",
            user_id="user-1", plan_id="plan-basic",
            amount=29.9, order_type="new", status="paid",
            payment_method="balance", paid_at=datetime.utcnow(),
        )
        db.add(order)
        await db.flush()
        assert order.status == "paid"


# ============================================================
# 17. 任务模型完整性测试
# ============================================================

class TestTaskModel:
    @pytest.mark.asyncio
    async def test_actual_channel_name_is_only_in_super_admin_task_list(self, db, seed_data):
        from app.api.admin.tasks import list_admin_tasks
        from app.models.channel import Channel
        from app.models.task import AsyncTask
        from app.models.user import User

        org_admin = User(
            id="user-org-admin",
            username="orgadmin",
            email="orgadmin@example.com",
            hashed_password="not-used-in-this-direct-endpoint-test",
            role="org_admin",
            org_id="org-1",
        )
        channel = Channel(
            id="ch-task-actual-name",
            name="Test Channel",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="not-returned",
        )
        task = AsyncTask(
            id="task-actual-channel-name",
            task_type="video",
            user_id="user-1",
            api_key_id="key-1",
            channel_id=channel.id,
            upstream_task_id="upstream-hidden",
            cost=1.2,
            charge=3.4,
            last_poll_error="internal poll detail",
        )
        db.add_all([org_admin, channel, task])
        await db.flush()

        super_admin = await db.get(User, "user-admin")
        regular_user = await db.get(User, "user-1")
        query_args = {"task_type": None, "status": None, "limit": 50, "offset": 0, "db": db}

        super_admin_response = await list_admin_tasks(user=super_admin, **query_args)
        org_admin_response = await list_admin_tasks(user=org_admin, **query_args)
        user_response = await list_admin_tasks(user=regular_user, **query_args)

        super_admin_task = next(item for item in super_admin_response["tasks"] if item["id"] == task.id)
        org_admin_task = next(item for item in org_admin_response["tasks"] if item["id"] == task.id)
        user_task = next(item for item in user_response["tasks"] if item["id"] == task.id)

        assert super_admin_task["actual_channel_name"] == "Test Channel"
        assert super_admin_task["cost"] == 1.2
        assert super_admin_task["upstream_task_id"] == "upstream-hidden"
        assert "actual_channel_name" not in org_admin_task
        assert "actual_channel_name" not in user_task
        assert "cost" not in org_admin_task
        assert "cost" not in user_task
        assert "upstream_task_id" not in org_admin_task
        assert "upstream_task_id" not in user_task
        assert "last_poll_error" not in org_admin_task
        assert "last_poll_error" not in user_task

    @pytest.mark.asyncio
    async def test_cancel_accepted_media_task_warns_charge_not_refunded(self, db, seed_data):
        from app.api.admin.tasks import cancel_admin_task
        from app.models.task import AsyncTask

        task = AsyncTask(
            id="task-cancel-upstream-accepted",
            task_type="video",
            user_id="user-1",
            api_key_id="key-1",
            upstream_task_id="upstream-accepted",
            status="running",
        )
        db.add(task)
        await db.flush()

        response = await cancel_admin_task(task.id, db=db, user=seed_data["user"])

        assert response["accepted_upstream"] is True
        assert "上游已受理" in response["message"]
        assert "不会自动退款" in response["message"]

    @pytest.mark.asyncio
    async def test_task_fields(self, db, seed_data):
        from app.models.task import AsyncTask
        task = AsyncTask(
            id=str(uuid.uuid4()), task_type="midjourney",
            user_id="user-1", api_key_id="key-1",
            action="imagine", mj_task_id="mj-123",
        )
        db.add(task)
        await db.flush()
        assert task.status == "pending"
        assert task.progress == 0

    @pytest.mark.asyncio
    async def test_task_parent_relationship(self, db, seed_data):
        from app.models.task import AsyncTask
        parent = AsyncTask(id="task-parent", task_type="midjourney",
                          user_id="user-1", api_key_id="key-1", action="imagine")
        child = AsyncTask(id="task-child", task_type="midjourney",
                         user_id="user-1", api_key_id="key-1",
                         action="upscale", parent_task_id="task-parent")
        db.add_all([parent, child])
        await db.flush()
        assert child.parent_task_id == parent.id


# ============================================================
# 18. 渠道模型目录可用性（轻量生命周期）
# ============================================================

class TestChannelModelAvailabilityLifecycle:
    @pytest.mark.asyncio
    async def test_directory_check_does_not_auto_import_unknown_models(self, db):
        """目录校验只能维护已录入模型，未知上游 ID 必须由管理员显式导入。"""
        from app.core.model_sync import _apply_channel_model_sync, import_selected_catalog_models
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="catalog-explicit-import-channel",
            name="Catalog Explicit Import",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="test-key",
        )
        existing = ChannelModel(
            id="catalog-explicit-existing",
            channel_id=channel.id,
            model_name="recorded-model",
            upstream_model="recorded-model",
            availability_tracking=True,
            availability_status="active",
        )
        db.add_all([channel, existing])
        await db.flush()

        checked = await _apply_channel_model_sync(
            db, channel, ["recorded-model", "unrecorded-model"],
        )
        assert checked["added"] == 0
        assert checked["unrecorded"] == 1
        models_after_check = (await db.execute(
            select(ChannelModel).where(ChannelModel.channel_id == channel.id)
        )).scalars().all()
        assert {model.upstream_model for model in models_after_check} == {"recorded-model"}

        imported = await import_selected_catalog_models(
            db,
            channel,
            ["unrecorded-model"],
            upstream_ids=["recorded-model", "unrecorded-model"],
        )
        assert imported["imported"] == 1
        new_model = (await db.execute(
            select(ChannelModel).where(ChannelModel.upstream_model == "unrecorded-model")
        )).scalar_one()
        assert new_model.availability_tracking is True
        assert new_model.price_source is None
        assert new_model.input_price == 0
        assert new_model.output_price == 0

    @pytest.mark.asyncio
    async def test_three_safe_missing_syncs_isolate_only_current_channel_mapping(self, db):
        """连续三次成功目录同步缺失才隔离；重新出现后自动恢复。"""
        from app.core.model_sync import _apply_channel_model_sync
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="availability-channel",
            name="Availability Test",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="test-key",
            auto_sync_enabled=True,
        )
        found = ChannelModel(
            id="availability-found",
            channel_id=channel.id,
            model_name="found-model",
            upstream_model="found-model",
            is_active=True,
            availability_tracking=True,
            availability_status="active",
        )
        missing = ChannelModel(
            id="availability-missing",
            channel_id=channel.id,
            model_name="old-model",
            upstream_model="old-model",
            is_active=True,
            availability_tracking=True,
            availability_status="active",
        )
        manual = ChannelModel(
            id="availability-manual",
            channel_id=channel.id,
            model_name="manual-model",
            upstream_model="manual-model",
            is_active=True,
            availability_tracking=False,
            availability_status="manual",
        )
        db.add_all([channel, found, missing, manual])
        await db.flush()

        first = await _apply_channel_model_sync(db, channel, ["found-model"])
        assert first["suspected"] == 1
        assert missing.is_active is True
        assert missing.availability_status == "suspect"
        assert missing.missing_sync_count == 1
        assert manual.availability_status == "manual"
        assert manual.missing_sync_count == 0

        await _apply_channel_model_sync(db, channel, ["found-model"])
        third = await _apply_channel_model_sync(db, channel, ["found-model"])
        assert third["isolated"] == 1
        assert missing.is_active is False
        assert missing.availability_status == "isolated"
        assert missing.missing_sync_count == 3

        recovered = await _apply_channel_model_sync(db, channel, ["found-model", "old-model"])
        assert recovered["reactivated"] == 1
        assert missing.is_active is True
        assert missing.availability_status == "active"
        assert missing.missing_sync_count == 0

    @pytest.mark.asyncio
    async def test_catalog_shrink_guard_never_marks_models_missing(self, db):
        """上游目录骤减时，仅记录告警，不能批量改变可用性。"""
        from app.core.model_sync import _apply_channel_model_sync
        from app.models.channel import Channel, ChannelModel

        channel = Channel(
            id="availability-guard-channel",
            name="Availability Guard",
            provider="openai",
            base_url="https://example.com/v1",
            api_key="test-key",
            auto_sync_enabled=True,
        )
        models = [
            ChannelModel(
                id=f"availability-guard-{index}",
                channel_id=channel.id,
                model_name=f"model-{index}",
                upstream_model=f"model-{index}",
                is_active=True,
                availability_tracking=True,
                availability_status="active",
            )
            for index in range(8)
        ]
        db.add(channel)
        db.add_all(models)
        await db.flush()

        result = await _apply_channel_model_sync(db, channel, ["model-0"])
        assert result["warnings"]
        assert result["suspected"] == 0
        assert result["isolated"] == 0
        assert all(model.is_active for model in models)
        assert all(model.missing_sync_count == 0 for model in models)


# ============================================================
# 运行入口
# ============================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
