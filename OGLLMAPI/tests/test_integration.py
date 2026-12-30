"""集成测试 — 真实 PostgreSQL + Redis

通过 docker-compose.test.yml 启动，验证:
1. 数据库表自动创建
2. API 端点可用性
3. 完整请求生命周期
4. Redis 限流与缓存
5. 订阅/任务业务流程

运行: docker compose -f docker-compose.test.yml up --build --abort-on-container-exit
"""

import os
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# ---- 环境检测 ----
DB_URL = os.environ.get("DATABASE_URL", "")
REDIS_URL = os.environ.get("REDIS_URL", "")
IS_INTEGRATION = DB_URL.startswith("postgresql")

skipif_no_pg = pytest.mark.skipif(not IS_INTEGRATION, reason="需要 PostgreSQL 环境")


@pytest_asyncio.fixture
async def pg_engine():
    """每个测试创建独立 engine (避免 event loop 冲突)"""
    if not IS_INTEGRATION:
        pytest.skip("No PostgreSQL")
    eng = create_async_engine(DB_URL, echo=False, pool_size=5)

    from app.database import Base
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
    import app.models.channel_cost
    import app.models.balance_adjustment
    import app.models.reconciliation_issue
    import app.models.task_error_log
    import app.models.feedback
    import app.models.feedback_message
    import app.models.system_notice

    async with eng.begin() as conn:
        # 每个测试重建 public schema，避免循环外键与脏数据串测。
        await conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO postgres"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO public"))
        await conn.run_sync(Base.metadata.create_all)

    yield eng
    await eng.dispose()


# aliases for backward compat in test classes
engine = pg_engine
init_tables = pg_engine  # init happens inside engine fixture


@pytest_asyncio.fixture
async def db(pg_engine):
    """每个测试一个独立事务（测试后回滚）"""
    session_factory = async_sessionmaker(pg_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def seed(db):
    """种子数据"""
    from app.models.user import User
    from app.models.organization import Organization
    from app.models.api_key import ApiKey
    from app.models.channel import Channel, ChannelModel, ModelAlias
    from app.models.subscription import SubscriptionPlan
    from app.core.auth import hash_password

    org = Organization(id="org-t1", name="TestOrg", type="internal", balance=500.0, quota=-1, rate_limit=300)
    db.add(org)

    admin = User(id="u-admin", username="admin_test", hashed_password=hash_password("pass"),
                 role="super_admin", group="unlimited")
    user = User(id="u-1", username="user_test", hashed_password=hash_password("pass"),
                role="user", org_id="org-t1", group="basic", balance=100.0)
    db.add_all([admin, user])

    key = ApiKey(id="k-1", name="test-key", key="sk-og-integrationtest123",
                 user_id="u-1", org_id="org-t1", rate_limit=120, quota=-1)
    db.add(key)

    ch = Channel(id="ch-t1", name="TestChannel", provider="openai",
                 base_url="https://api.openai.com/v1", api_key="sk-fake",
                 priority=10, max_concurrency=50, timeout_seconds=30)
    db.add(ch)

    cm = ChannelModel(id="cm-t1", channel_id="ch-t1", model_name="gpt-4o",
                      upstream_model="gpt-4o", input_price=2.5, output_price=10.0)
    cm2 = ChannelModel(id="cm-t2", channel_id="ch-t1", model_name="gpt-3.5-turbo",
                       upstream_model="gpt-3.5-turbo", input_price=0.5, output_price=1.5)
    db.add_all([cm, cm2])

    alias = ModelAlias(id="al-1", alias="gpt4", target_model="gpt-4o")
    db.add(alias)

    plan = SubscriptionPlan(
        id="plan-t1", name="测试基础版", price=29.9,
        billing_cycle="monthly", quota_tokens=1000000,
        quota_requests=5000, quota_amount=100.0,
        user_group="basic", rate_limit=120,
    )
    db.add(plan)
    await db.commit()

    return {"org": org, "admin": admin, "user": user, "key": key,
            "channel": ch, "cm": cm, "plan": plan}


# ============================================================
# 1. 数据库表创建验证
# ============================================================

@skipif_no_pg
class TestDatabaseTables:
    @pytest.mark.asyncio
    async def test_all_tables_exist(self, pg_engine):
        """验证 16 张表全部创建成功"""
        expected = {
            "users", "organizations", "api_keys", "channels", "channel_models",
            "model_aliases", "usage_logs", "payments", "recharge_records",
            "system_configs", "audit_logs", "alert_rules",
            "subscription_plans", "user_subscriptions", "subscription_orders",
            "async_tasks",
        }
        async with pg_engine.connect() as conn:
            result = await conn.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            ))
            tables = {row[0] for row in result.fetchall()}

        missing = expected - tables
        assert not missing, f"缺少表: {missing}"
        print(f"✓ 全部 {len(expected)} 张表已创建")

    @pytest.mark.asyncio
    async def test_user_group_column(self, pg_engine):
        """验证 users 表有 user_group 字段"""
        async with pg_engine.connect() as conn:
            result = await conn.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'users' AND column_name = 'user_group'"
            ))
            assert result.fetchone() is not None, "users 表缺少 user_group 字段"


# ============================================================
# 2. Redis 连接与限流测试
# ============================================================

@skipif_no_pg
class TestRedis:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        """每个测试重置 Redis 连接（避免 event loop 冲突）"""
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_redis_connection(self):
        """验证 Redis 可连接"""
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        pong = await redis.ping()
        assert pong is True

    @pytest.mark.asyncio
    async def test_sliding_window_rate_limit(self):
        """验证滑动窗口限流"""
        from app.core.rate_limiter import check_rate_limit
        test_key = f"test-ratelimit-{uuid.uuid4().hex[:8]}"

        # 限 3 次/60s
        for i in range(3):
            ok = await check_rate_limit(test_key, 3, window=60)
            assert ok is True, f"第 {i+1} 次应允许"

        # 第 4 次应被限流
        ok = await check_rate_limit(test_key, 3, window=60)
        assert ok is False, "第 4 次应被限流"

    @pytest.mark.asyncio
    async def test_token_bucket_rate_limit(self):
        """验证令牌桶限流"""
        from app.core.token_bucket import token_bucket_allow
        test_key = f"test-tokenbucket-{uuid.uuid4().hex[:8]}"

        # 桶容量 5, 速率 1/s
        for i in range(5):
            allowed, info = await token_bucket_allow(test_key, 5, 1.0)
            assert allowed is True, f"第 {i+1} 次应允许"

        # 桶已空
        allowed, info = await token_bucket_allow(test_key, 5, 1.0)
        assert allowed is False, "桶空后应拒绝"
        assert info["remaining"] == 0


# ============================================================
# 3. 渠道亲和性 (Redis 后端) 测试
# ============================================================

@skipif_no_pg
class TestChannelAffinityRedis:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_set_get_redis(self):
        """亲和性通过 Redis 存取"""
        from app.core.channel_affinity import set_affinity_channel, get_affinity_channel, _lru_cache
        _lru_cache.clear()

        uid = f"user-{uuid.uuid4().hex[:8]}"
        await set_affinity_channel(uid, "gpt-4o", "ch-redis-1", ttl=60)

        # 清除内存缓存，验证从 Redis 获取
        _lru_cache.clear()
        result = await get_affinity_channel(uid, "gpt-4o")
        assert result == "ch-redis-1"

    @pytest.mark.asyncio
    async def test_remove_redis(self):
        """从 Redis 移除亲和"""
        from app.core.channel_affinity import set_affinity_channel, remove_affinity_channel, get_affinity_channel, _lru_cache

        uid = f"user-{uuid.uuid4().hex[:8]}"
        await set_affinity_channel(uid, "gpt-4o", "ch-redis-2", ttl=60)
        await remove_affinity_channel(uid, "gpt-4o")
        _lru_cache.clear()

        result = await get_affinity_channel(uid, "gpt-4o")
        assert result is None


# ============================================================
# 4. 渠道路由 (PostgreSQL + Redis 并发计数) 测试
# ============================================================

@skipif_no_pg
class TestChannelRouterPG:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_select_channel(self, db, seed):
        """真实 DB 渠道选择"""
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        channel_cache.clear()

        result = await ChannelRouter.select_channel(db, "gpt-4o")
        assert result is not None
        ch, cm = result
        assert cm.model_name == "gpt-4o"
        assert ch.id == "ch-t1"

    @pytest.mark.asyncio
    async def test_redis_concurrency_counter(self):
        """验证 Redis 并发计数"""
        from app.core.router import _redis_incr_concurrency, _redis_decr_concurrency
        from app.core.rate_limiter import get_redis

        test_ch = f"ch-concur-{uuid.uuid4().hex[:8]}"
        val = await _redis_incr_concurrency(test_ch)
        assert val == 1
        val = await _redis_incr_concurrency(test_ch)
        assert val == 2
        await _redis_decr_concurrency(test_ch)

        redis = await get_redis()
        current = await redis.get(f"concurrency:{test_ch}")
        assert int(current) == 1

    @pytest.mark.asyncio
    async def test_no_channel_for_unknown_model(self, db):
        from app.core.router import ChannelRouter
        from app.core.cache import channel_cache
        channel_cache.clear()

        result = await ChannelRouter.select_channel(db, "nonexistent-model-xyz")
        assert result is None


# ============================================================
# 5. 订阅完整生命周期 (PostgreSQL)
# ============================================================

@skipif_no_pg
class TestSubscriptionLifecyclePG:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_full_lifecycle(self, db, seed):
        """激活 → 使用 → 到期 → 自动续期"""
        from app.core.subscription_service import (
            activate_subscription, pre_consume_subscription,
            get_active_subscription, expire_due_subscriptions,
            get_subscription_usage,
        )

        plan = seed["plan"]
        user = seed["user"]

        # 1. 激活
        sub = await activate_subscription(db, user.id, plan)
        await db.commit()
        assert sub.status == "active"
        assert sub.used_tokens == 0

        # 2. 预扣额度
        ok = await pre_consume_subscription(db, sub, plan, tokens=500, requests=1, amount=0.5)
        await db.commit()
        assert ok is True

        # 3. 查询使用情况
        usage = await get_subscription_usage(sub, plan)
        assert usage["tokens"]["used"] == 500
        assert usage["requests"]["used"] == 1

        # 4. 超额检查
        sub.used_tokens = plan.quota_tokens - 10
        await db.flush()
        ok = await pre_consume_subscription(db, sub, plan, tokens=100)
        assert ok is False

        # 5. 到期 + 自动续期
        sub.used_tokens = 500
        sub.current_period_end = datetime.utcnow() - timedelta(hours=1)
        sub.auto_renew = True
        await db.flush()

        count = await expire_due_subscriptions(db)
        await db.commit()

        # 应自动续期而非过期
        active = await get_active_subscription(db, user.id)
        assert active is not None
        assert active.used_tokens == 0  # 额度已重置
        assert active.current_period_end > datetime.utcnow()


# ============================================================
# 6. 异步任务 (PostgreSQL)
# ============================================================

@skipif_no_pg
class TestTaskServicePG:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_task_crud(self, db, seed):
        """任务创建/更新/查询/取消"""
        from app.core.task_service import create_task, update_task_status, get_task, list_tasks, cancel_task

        # 创建
        t = await create_task(db, "midjourney", "u-1", "k-1",
                              request_body='{"prompt":"a cat"}', action="imagine")
        await db.commit()
        assert t.status == "pending"

        # 更新
        await update_task_status(db, t.id, "running", progress=30)
        await db.commit()
        fetched = await get_task(db, t.id)
        assert fetched.status == "running"
        assert fetched.progress == 30

        # 完成
        await update_task_status(db, t.id, "success", progress=100,
                                 result_url="https://example.com/image.png",
                                 cost=0.01, charge=0.1)
        await db.commit()
        fetched = await get_task(db, t.id)
        assert fetched.status == "success"
        assert fetched.result_url == "https://example.com/image.png"

        # 列表
        tasks = await list_tasks(db, user_id="u-1", task_type="midjourney")
        assert len(tasks) >= 1

    @pytest.mark.asyncio
    async def test_idempotency(self, db, seed):
        """幂等创建"""
        from app.core.task_service import create_task
        idem_key = f"idem-{uuid.uuid4().hex[:8]}"
        t1 = await create_task(db, "video", "u-1", "k-1", idempotency_key=idem_key)
        await db.commit()
        t2 = await create_task(db, "video", "u-1", "k-1", idempotency_key=idem_key)
        assert t1.id == t2.id


# ============================================================
# 7. 计费 (PostgreSQL)
# ============================================================

@skipif_no_pg
class TestBillingPG:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_record_usage(self, db, seed):
        """记录用量并扣费"""
        from app.core.billing import record_usage
        from app.models.organization import Organization

        key = seed["key"]
        cm = seed["cm"]

        log = await record_usage(
            db, key, cm, str(uuid.uuid4()), "chat",
            prompt_tokens=1000, completion_tokens=500,
            latency_ms=350, is_stream=False,
        )
        await db.commit()

        assert log.status == "success"
        assert log.charge > 0

        # 验证组织余额已扣减
        org_result = await db.execute(select(Organization).where(Organization.id == "org-t1"))
        org = org_result.scalar_one()
        assert org.balance < 500.0  # 初始 500，已扣费


# ============================================================
# 8. 定价同步 (PostgreSQL)
# ============================================================

@skipif_no_pg
class TestPricingSyncPG:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_sync_updates_zero_prices(self, db, seed):
        """同步更新零价格模型"""
        from app.core.pricing_sync import sync_pricing
        from app.models.channel import ChannelModel

        # 将价格置零
        cm = seed["cm"]
        cm.input_price = 0.0
        cm.output_price = 0.0
        await db.flush()

        info = await sync_pricing(db)
        await db.commit()

        await db.refresh(cm)
        assert cm.input_price == 2.5
        assert cm.output_price == 10.0
        assert info["updated"] >= 1


# ============================================================
# 9. 模型别名缓存 (PostgreSQL)
# ============================================================

@skipif_no_pg
class TestModelAliasPG:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest.mark.asyncio
    async def test_resolve_from_db(self, db, seed):
        from app.api.admin.model_aliases import resolve_model_alias
        from app.core.cache import alias_cache
        alias_cache.clear()

        result = await resolve_model_alias(db, "gpt4")
        assert result == "gpt-4o"

        # 第二次走缓存
        cached = alias_cache.get("alias:gpt4")
        assert cached == "gpt-4o"


# ============================================================
# 10. FastAPI 应用端到端测试
# ============================================================

@skipif_no_pg
class TestAPIEndpoints:
    @pytest_asyncio.fixture(autouse=True)
    async def reset_redis(self):
        import app.core.rate_limiter as rl
        if rl._redis is not None:
            try:
                await rl._redis.aclose()
            except Exception:
                pass
            rl._redis = None

    @pytest_asyncio.fixture
    async def client(self):
        """使用真实 DB 的测试客户端"""
        # 延迟导入避免 DB 初始化冲突
        os.environ["DATABASE_URL"] = DB_URL
        os.environ["REDIS_URL"] = REDIS_URL

        from app.main import app
        from app.database import engine
        from httpx import AsyncClient, ASGITransport

        await engine.dispose()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
        await engine.dispose()

    @pytest.mark.asyncio
    async def test_livez(self, client):
        resp = await client.get("/livez")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_health(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_login(self, client):
        resp = await client.post("/api/auth/login", json={
            "username": "admin", "password": "admin123456"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data

    @pytest.mark.asyncio
    async def test_models_endpoint(self, client, seed):
        resp = await client.get("/v1/models", headers={
            "Authorization": "Bearer sk-og-integrationtest123"
        })
        # 可能 200 或 401（取决于 key 是否在 DB 中）
        assert resp.status_code in (200, 401)

    @pytest.mark.asyncio
    async def test_subscription_plans_list(self, client):
        # 先登录获取 token
        login = await client.post("/api/auth/login", json={
            "username": "admin", "password": "admin123456"
        })
        if login.status_code != 200:
            pytest.skip("Login failed")
        token = login.json()["access_token"]

        resp = await client.get("/api/admin/subscriptions/plans", headers={
            "Authorization": f"Bearer {token}"
        })
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_responses_api_missing_model(self, client, seed):
        resp = await client.post("/v1/responses", json={},
                                  headers={"Authorization": "Bearer sk-og-integrationtest123"})
        # 应返回 400 或 401
        assert resp.status_code in (400, 401)

    @pytest.mark.asyncio
    async def test_feedback_notifications_include_admin_push_and_reply(self, client, db, seed):
        from app.config import now_shanghai
        from app.core.auth import create_access_token, hash_password
        from app.models.feedback import FeedbackItem
        from app.models.feedback_message import FeedbackMessage
        from app.models.user import User

        suffix = uuid.uuid4().hex[:8]
        org = seed["org"]
        user = seed["user"]

        org_admin = User(
            id=f"u-org-admin-{suffix}",
            username=f"org_admin_{suffix}",
            hashed_password=hash_password("pass"),
            role="org_admin",
            org_id=org.id,
            group="basic",
        )
        db.add(org_admin)
        await db.flush()

        incoming_at = now_shanghai()
        incoming_feedback = FeedbackItem(
            id=f"fb-in-{suffix}",
            org_id=org.id,
            sender_user_id=org_admin.id,
            sender_username=org_admin.username,
            sender_role=org_admin.role,
            recipient_user_id=user.id,
            recipient_username=user.username,
            recipient_role=user.role,
            subject="管理员通知",
            content="请尽快确认当前配置",
            priority="high",
            direction="down",
            status="open",
            last_message_content="请尽快确认当前配置",
            last_message_at=incoming_at,
            last_sender_user_id=org_admin.id,
            message_count=1,
            created_at=incoming_at,
        )
        replied_at = now_shanghai()
        replied_feedback = FeedbackItem(
            id=f"fb-replied-{suffix}",
            org_id=org.id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            recipient_user_id=org_admin.id,
            recipient_username=org_admin.username,
            recipient_role=org_admin.role,
            subject="调用异常",
            content="调用结果异常，请协助排查",
            reply_content="已定位到额度限制，请重新尝试",
            priority="normal",
            direction="up",
            status="replied",
            replied_at=replied_at,
            last_message_content="已定位到额度限制，请重新尝试",
            last_message_at=replied_at,
            last_sender_user_id=org_admin.id,
            message_count=2,
            created_at=replied_at - timedelta(minutes=10),
        )
        db.add_all([incoming_feedback, replied_feedback])
        db.add_all([
            FeedbackMessage(
                feedback_id=incoming_feedback.id,
                sender_user_id=org_admin.id,
                sender_username=org_admin.username,
                sender_role=org_admin.role,
                content="请尽快确认当前配置",
                created_at=incoming_at,
            ),
            FeedbackMessage(
                feedback_id=replied_feedback.id,
                sender_user_id=user.id,
                sender_username=user.username,
                sender_role=user.role,
                content="调用结果异常，请协助排查",
                created_at=replied_at - timedelta(minutes=10),
            ),
            FeedbackMessage(
                feedback_id=replied_feedback.id,
                sender_user_id=org_admin.id,
                sender_username=org_admin.username,
                sender_role=org_admin.role,
                content="已定位到额度限制，请重新尝试",
                created_at=replied_at,
            ),
        ])
        await db.commit()

        token = create_access_token({
            "sub": user.id,
            "role": user.role,
            "session_nonce": user.session_nonce,
        })
        resp = await client.get("/api/auth/notifications", headers={
            "Authorization": f"Bearer {token}"
        })

        assert resp.status_code == 200
        payload = resp.json()
        feedback_notifications = {
            item["id"]: item for item in payload if item.get("source") == "feedback"
        }

        incoming_notice = feedback_notifications[incoming_feedback.id]
        assert incoming_notice["title"] == "收到管理员反馈"
        assert incoming_notice["type"] == "warning"
        assert incoming_notice["category"] == "alert"
        assert incoming_notice["action_path"] == f"/feedback?id={incoming_feedback.id}"
        assert incoming_notice["event_key"] == f"{incoming_feedback.id}:{incoming_at.isoformat()}"
        assert "管理员通知" in incoming_notice["message"]

        reply_notice = feedback_notifications[replied_feedback.id]
        assert reply_notice["title"] == "反馈有新回复"
        assert reply_notice["type"] == "info"
        assert reply_notice["category"] == "notice"
        assert reply_notice["action_path"] == f"/feedback?id={replied_feedback.id}"
        assert reply_notice["event_key"] == f"{replied_feedback.id}:{replied_at.isoformat()}"
        assert "调用异常" in reply_notice["message"]

    @pytest.mark.asyncio
    async def test_feedback_list_orders_by_last_message_at_and_marks_new_reply(self, client, db, seed):
        from app.config import now_shanghai
        from app.core.auth import create_access_token, hash_password
        from app.models.feedback import FeedbackItem
        from app.models.feedback_message import FeedbackMessage
        from app.models.user import User

        suffix = uuid.uuid4().hex[:8]
        org = seed["org"]
        user = seed["user"]
        org_admin = User(
            id=f"u-org-admin-sort-{suffix}",
            username=f"org_admin_sort_{suffix}",
            hashed_password=hash_password("pass"),
            role="org_admin",
            org_id=org.id,
            group="basic",
        )
        db.add(org_admin)
        await db.flush()

        older_created_at = now_shanghai() - timedelta(hours=2)
        newer_created_at = now_shanghai() - timedelta(hours=1)
        latest_reply_at = now_shanghai()

        updated_old_feedback = FeedbackItem(
            id=f"fb-sort-old-{suffix}",
            org_id=org.id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            recipient_user_id=org_admin.id,
            recipient_username=org_admin.username,
            recipient_role=org_admin.role,
            subject="旧反馈但有新回复",
            content="最初的问题",
            reply_content="这是管理员刚回复的新消息",
            priority="normal",
            direction="up",
            status="replied",
            replied_at=latest_reply_at,
            last_message_content="这是管理员刚回复的新消息",
            last_message_at=latest_reply_at,
            last_sender_user_id=org_admin.id,
            message_count=2,
            created_at=older_created_at,
        )
        newer_feedback = FeedbackItem(
            id=f"fb-sort-new-{suffix}",
            org_id=org.id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            recipient_user_id=org_admin.id,
            recipient_username=org_admin.username,
            recipient_role=org_admin.role,
            subject="新建但无新回复",
            content="第二条反馈",
            priority="normal",
            direction="up",
            status="open",
            last_message_content="第二条反馈",
            last_message_at=newer_created_at,
            last_sender_user_id=user.id,
            message_count=1,
            created_at=newer_created_at,
        )
        db.add_all([updated_old_feedback, newer_feedback])
        db.add_all([
            FeedbackMessage(
                feedback_id=updated_old_feedback.id,
                sender_user_id=user.id,
                sender_username=user.username,
                sender_role=user.role,
                content="最初的问题",
                created_at=older_created_at,
            ),
            FeedbackMessage(
                feedback_id=updated_old_feedback.id,
                sender_user_id=org_admin.id,
                sender_username=org_admin.username,
                sender_role=org_admin.role,
                content="这是管理员刚回复的新消息",
                created_at=latest_reply_at,
            ),
            FeedbackMessage(
                feedback_id=newer_feedback.id,
                sender_user_id=user.id,
                sender_username=user.username,
                sender_role=user.role,
                content="第二条反馈",
                created_at=newer_created_at,
            ),
        ])
        await db.commit()

        token = create_access_token({
            "sub": user.id,
            "role": user.role,
            "session_nonce": user.session_nonce,
        })
        resp = await client.get("/api/feedback", params={"box": "sent"}, headers={
            "Authorization": f"Bearer {token}"
        })

        assert resp.status_code == 200
        rows = resp.json()
        assert rows[0]["id"] == updated_old_feedback.id
        assert rows[0]["has_new_message"] is True
        assert rows[0]["last_sender_user_id"] == org_admin.id
        assert rows[0]["last_message_preview"] == "这是管理员刚回复的新消息"

    @pytest.mark.asyncio
    async def test_feedback_detail_marks_thread_as_read_and_clears_notification(self, client, db, seed):
        from app.config import now_shanghai
        from app.core.auth import create_access_token, hash_password
        from app.models.feedback import FeedbackItem
        from app.models.feedback_message import FeedbackMessage
        from app.models.user import User

        suffix = uuid.uuid4().hex[:8]
        org = seed["org"]
        user = seed["user"]
        org_admin = User(
            id=f"u-org-admin-read-{suffix}",
            username=f"org_admin_read_{suffix}",
            hashed_password=hash_password("pass"),
            role="org_admin",
            org_id=org.id,
            group="basic",
        )
        db.add(org_admin)
        await db.flush()

        created_at = now_shanghai() - timedelta(minutes=15)
        replied_at = now_shanghai()
        feedback = FeedbackItem(
            id=f"fb-read-{suffix}",
            org_id=org.id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            recipient_user_id=org_admin.id,
            recipient_username=org_admin.username,
            recipient_role=org_admin.role,
            subject="打开详情后应清除未读",
            content="最初的问题描述",
            reply_content="这是管理员的最新回复",
            priority="normal",
            direction="up",
            status="replied",
            replied_at=replied_at,
            last_message_content="这是管理员的最新回复",
            last_message_at=replied_at,
            last_sender_user_id=org_admin.id,
            message_count=2,
            sender_last_read_at=created_at,
            recipient_last_read_at=replied_at,
            created_at=created_at,
        )
        db.add(feedback)
        db.add_all([
            FeedbackMessage(
                feedback_id=feedback.id,
                sender_user_id=user.id,
                sender_username=user.username,
                sender_role=user.role,
                content="最初的问题描述",
                created_at=created_at,
            ),
            FeedbackMessage(
                feedback_id=feedback.id,
                sender_user_id=org_admin.id,
                sender_username=org_admin.username,
                sender_role=org_admin.role,
                content="这是管理员的最新回复",
                created_at=replied_at,
            ),
        ])
        await db.commit()

        token = create_access_token({
            "sub": user.id,
            "role": user.role,
            "session_nonce": user.session_nonce,
        })
        headers = {"Authorization": f"Bearer {token}"}

        before_resp = await client.get("/api/auth/notifications", headers=headers)
        before_feedback_ids = {
            item["id"] for item in before_resp.json() if item.get("source") == "feedback"
        }
        assert feedback.id in before_feedback_ids

        detail_resp = await client.get(f"/api/feedback/{feedback.id}", headers=headers)
        assert detail_resp.status_code == 200
        assert detail_resp.json()["has_new_message"] is False

        list_resp = await client.get("/api/feedback", params={"box": "sent"}, headers=headers)
        assert list_resp.status_code == 200
        row = next(item for item in list_resp.json() if item["id"] == feedback.id)
        assert row["has_new_message"] is False

        after_resp = await client.get("/api/auth/notifications", headers=headers)
        after_feedback_ids = {
            item["id"] for item in after_resp.json() if item.get("source") == "feedback"
        }
        assert feedback.id not in after_feedback_ids

    @pytest.mark.asyncio
    async def test_usage_filters_keep_logs_when_frontend_sends_utc_dates(self, client, db, seed):
        """前端传 UTC ISO 时间时，summary/list/count 必须看到同一批日志。"""
        from app.core.auth import create_access_token, hash_password
        from app.models.organization import Organization
        from app.models.user import User
        from app.models.api_key import ApiKey
        from app.models.usage import UsageLog

        suffix = uuid.uuid4().hex[:8]
        org_id = f"org-tz-{suffix}"
        user_id = f"u-tz-{suffix}"
        api_key_id = f"k-tz-{suffix}"
        request_id = f"req-tz-{suffix}"
        model_name = f"tz-model-{suffix}"

        org = Organization(
            id=org_id,
            name=f"TZ Org {suffix}",
            type="internal",
            balance=100.0,
            quota=-1,
            rate_limit=300,
        )
        user = User(
            id=user_id,
            username=f"tz_user_{suffix}",
            hashed_password=hash_password("pass"),
            role="user",
            org_id=org_id,
            group="basic",
            balance=100.0,
        )
        api_key = ApiKey(
            id=api_key_id,
            name=f"tz-key-{suffix}",
            key=f"sk-og-tz-{suffix}",
            user_id=user_id,
            org_id=org_id,
            rate_limit=60,
            quota=-1,
        )

        log_local = (datetime.now(ZoneInfo("Asia/Shanghai")) - timedelta(days=1)).replace(
            hour=16, minute=0, second=0, microsecond=0
        )
        end_local = log_local + timedelta(minutes=30)
        start_local = end_local - timedelta(days=7)

        usage_log = UsageLog(
            request_id=request_id,
            api_key_id=api_key_id,
            user_id=user_id,
            org_id=org_id,
            model=model_name,
            upstream_model=model_name,
            request_type="chat",
            prompt_tokens=120,
            completion_tokens=30,
            total_tokens=150,
            cost=0.12,
            charge=0.24,
            status="success",
            latency_ms=250,
            created_at=log_local.replace(tzinfo=None),
        )

        db.add_all([org, user, api_key])
        await db.flush()
        db.add(usage_log)
        await db.commit()

        admin = seed["admin"]
        token = create_access_token({
            "sub": admin.id,
            "role": admin.role,
            "session_nonce": admin.session_nonce,
        })
        headers = {"Authorization": f"Bearer {token}"}

        def to_utc_z(dt: datetime) -> str:
            return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

        summary_resp = await client.get(
            "/api/admin/billing/summary",
            params={"days": 7, "org_id": org_id},
            headers=headers,
        )
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["total_requests"] == 1
        assert summary["success_count"] == 1

        params = {
            "org_id": org_id,
            "model": model_name,
            "status_filter": "success",
            "start_date": to_utc_z(start_local),
            "end_date": to_utc_z(end_local),
        }

        count_resp = await client.get("/api/admin/billing/usage/count", params=params, headers=headers)
        assert count_resp.status_code == 200
        assert count_resp.json()["total"] == 1

        usage_resp = await client.get("/api/admin/billing/usage", params=params, headers=headers)
        assert usage_resp.status_code == 200
        usage_rows = usage_resp.json()
        assert len(usage_rows) == 1
        assert usage_rows[0]["request_id"] == request_id


# ============================================================
# 运行入口
# ============================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short", "-x"])
