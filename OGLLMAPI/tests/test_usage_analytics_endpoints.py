"""使用分析接口测试：组织/用户聚合、周月粒度趋势、角色隔离与 token 口径"""
from datetime import datetime
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.admin.billing import usage_by_model, usage_by_org, usage_by_user, usage_trend
from app.models.organization import Organization
from app.models.usage import UsageLog
from app.models.user import User

# 2026-11-02 是周一
MONDAY = datetime(2026, 11, 2, 10, 0, 0)
WEDNESDAY = datetime(2026, 11, 4, 10, 0, 0)
NEXT_MONDAY = datetime(2026, 11, 9, 10, 0, 0)
NEXT_MONTH = datetime(2026, 12, 5, 10, 0, 0)


def _account(role="user", org_id=None, uid="u-x"):
    return SimpleNamespace(id=uid, role=role, org_id=org_id)


def _log(user_id, org_id, *, tokens=100, charge=1.0, cost=0.5, model="gpt-test",
         billing_unit="token", created_at=MONDAY, status="success"):
    return UsageLog(
        request_id=f"req-{user_id}-{created_at}-{model}",
        api_key_id="key-1",
        user_id=user_id,
        org_id=org_id,
        model=model,
        upstream_model=model,
        prompt_tokens=tokens,
        completion_tokens=tokens,
        total_tokens=tokens * 2,
        charge=charge,
        cost=cost,
        status=status,
        billing_unit=billing_unit,
        created_at=created_at,
    )


@pytest_asyncio.fixture
async def analytics_db():
    import app.api.admin.billing  # noqa: F401 触发全部模型注册
    from app.database import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        session.add_all([
            Organization(id="org-a", name="组织A"),
            Organization(id="org-b", name="组织B"),
            User(id="u-super", username="super", email="super@t.cn", hashed_password="x", role="super_admin"),
            User(id="u-orgadmin", username="orgadmin", email="oa@t.cn", hashed_password="x", role="org_admin", org_id="org-a"),
            User(id="u-alice", username="alice", email="alice@t.cn", hashed_password="x", role="user", org_id="org-a"),
            User(id="u-bob", username="bob", email="bob@t.cn", hashed_password="x", role="user", org_id="org-b"),
            User(id="u-carol", username="carol", email="carol@t.cn", hashed_password="x", role="user"),
        ])
        await session.flush()

        session.add_all([
            # alice: 同一周的周一/周三各一笔
            _log("u-alice", "org-a", tokens=100, charge=1.0, created_at=MONDAY),
            _log("u-alice", "org-a", tokens=50, charge=0.5, created_at=WEDNESDAY),
            # alice: 按次计费的记录，token 不应计入
            _log("u-alice", "org-a", tokens=999, charge=2.0, model="video-model", billing_unit="request", created_at=WEDNESDAY),
            # bob: 下一周一笔
            _log("u-bob", "org-b", tokens=200, charge=3.0, created_at=NEXT_MONDAY),
            # carol: 无组织用户
            _log("u-carol", None, tokens=80, charge=0.8, created_at=MONDAY),
        ])
        await session.flush()
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_by_org_groups_personal_users_and_excludes_per_request_tokens(analytics_db):
    rows = await usage_by_org(days="all", limit=100, db=analytics_db, user=_account("super_admin", uid="u-super"))

    by_org = {r["org_id"]: r for r in rows}
    assert by_org[None]["org_name"] == "个人用户"
    assert by_org[None]["tokens"] == 160

    org_a = by_org["org-a"]
    assert org_a["org_name"] == "组织A"
    assert org_a["requests"] == 3
    assert org_a["tokens"] == 300  # 100*2 + 50*2，排除按次计费的 999*2
    assert org_a["charge"] == pytest.approx(3.5)

    assert by_org["org-b"]["tokens"] == 400


@pytest.mark.asyncio
async def test_by_org_rejects_non_super_admin(analytics_db):
    with pytest.raises(HTTPException) as exc:
        await usage_by_org(days="all", limit=100, db=analytics_db, user=_account("org_admin", org_id="org-a"))
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_by_user_scopes_by_role(analytics_db):
    super_rows = await usage_by_user(days="all", limit=100, db=analytics_db, user=_account("super_admin", uid="u-super"))
    names = {r["username"] for r in super_rows}
    assert names == {"alice", "bob", "carol"}

    # super_admin 按组织过滤
    org_a_rows = await usage_by_user(days="all", limit=100, org_id="org-a", db=analytics_db, user=_account("super_admin", uid="u-super"))
    assert {r["username"] for r in org_a_rows} == {"alice"}

    # personal 虚拟组
    personal_rows = await usage_by_user(days="all", limit=100, org_id="personal", db=analytics_db, user=_account("super_admin", uid="u-super"))
    assert {r["username"] for r in personal_rows} == {"carol"}
    assert personal_rows[0]["org_name"] == "个人用户"

    # org_admin 即使传别的 org_id 也强制限定本组织
    oa_rows = await usage_by_user(days="all", limit=100, org_id="org-b", db=analytics_db, user=_account("org_admin", org_id="org-a", uid="u-orgadmin"))
    assert {r["username"] for r in oa_rows} == {"alice"}

    # 普通用户无权访问
    with pytest.raises(HTTPException) as exc:
        await usage_by_user(days="all", limit=100, db=analytics_db, user=_account("user", uid="u-alice"))
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_by_user_excludes_soft_deleted_users(analytics_db):
    session = analytics_db
    session.add(User(
        id="u-deleted",
        username="deleted_abcd1234_1",
        email="deleted-u-deleted@local.invalid",
        hashed_password="x",
        role="user",
        org_id="org-a",
        group="deleted",
        is_active=False,
    ))
    session.add(_log("u-deleted", "org-a", tokens=70, charge=0.7, created_at=MONDAY))
    await session.flush()

    rows = await usage_by_user(days="all", limit=100, db=session, user=_account("super_admin", uid="u-super"))
    names = {r["username"] for r in rows}
    assert names == {"alice", "bob", "carol"}
    assert "deleted_abcd1234_1" not in names


@pytest.mark.asyncio
async def test_trend_week_granularity_buckets_by_monday(analytics_db):
    rows = await usage_trend(
        days=None,
        start_date=datetime(2026, 11, 2),
        end_date=datetime(2026, 11, 10),
        granularity="week",
        db=analytics_db,
        user=_account("super_admin", uid="u-super"),
    )
    buckets = {r["date"]: r for r in rows}
    # 周一/周三同一周合并，下一周一单独一桶
    assert buckets["2026-11-02"]["requests"] == 4  # alice 3 + carol 1
    assert buckets["2026-11-02"]["tokens"] == 460  # (200+100) + 160，排除按次计费记录
    assert buckets["2026-11-09"]["requests"] == 1
    assert buckets["2026-11-09"]["tokens"] == 400


@pytest.mark.asyncio
async def test_trend_month_granularity(analytics_db):
    session = analytics_db
    session.add(_log("u-carol", None, tokens=10, charge=0.1, created_at=NEXT_MONTH))
    await session.flush()

    rows = await usage_trend(
        days=None,
        start_date=datetime(2026, 11, 1),
        end_date=datetime(2026, 12, 31),
        granularity="month",
        db=session,
        user=_account("super_admin", uid="u-super"),
    )
    buckets = {r["date"]: r for r in rows}
    assert buckets["2026-11-01"]["requests"] == 5
    assert buckets["2026-12-01"]["requests"] == 1


@pytest.mark.asyncio
async def test_trend_rejects_unknown_granularity(analytics_db):
    with pytest.raises(HTTPException) as exc:
        await usage_trend(days="all", granularity="hour", db=analytics_db, user=_account("super_admin", uid="u-super"))
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_trend_org_filter_personal(analytics_db):
    rows = await usage_trend(
        days=None,
        start_date=datetime(2026, 11, 2),
        end_date=datetime(2026, 11, 3),
        granularity="day",
        org_id="personal",
        db=analytics_db,
        user=_account("super_admin", uid="u-super"),
    )
    used = [r for r in rows if r["requests"] > 0]
    assert len(used) == 1
    assert used[0]["date"] == "2026-11-02"
    assert used[0]["tokens"] == 160


@pytest.mark.asyncio
async def test_by_model_excludes_per_request_tokens(analytics_db):
    rows = await usage_by_model(days="all", org_id=None, db=analytics_db, user=_account("super_admin", uid="u-super"))
    by_model = {r["model"]: r for r in rows}
    assert by_model["gpt-test"]["tokens"] == 300 + 400 + 160
    assert "video-model" not in by_model or by_model["video-model"]["tokens"] == 0
