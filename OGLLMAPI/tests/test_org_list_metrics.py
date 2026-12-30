from datetime import datetime, timedelta

import pytest
import pytest_asyncio


@pytest_asyncio.fixture
async def db():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    from app.database import Base
    import app.models.user  # noqa: F401
    import app.models.organization  # noqa: F401
    import app.models.api_key  # noqa: F401
    import app.models.usage  # noqa: F401
    import app.models.payment  # noqa: F401
    import app.models.config  # noqa: F401
    import app.models.subscription  # noqa: F401
    import app.models.task  # noqa: F401
    import app.models.channel  # noqa: F401
    import app.models.channel_cost  # noqa: F401
    import app.models.balance_adjustment  # noqa: F401
    import app.models.distribution  # noqa: F401
    import app.models.invitation  # noqa: F401

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()


async def _seed(db):
    from app.config import now_shanghai
    from app.models.api_key import ApiKey
    from app.models.organization import Organization
    from app.models.usage import UsageLog
    from app.models.user import User

    now = now_shanghai()
    month_start = datetime(now.year, now.month, 1)

    org_a = Organization(id="org-a", name="Org A", balance=100, quota=-1)
    org_b = Organization(id="org-b", name="Org B", balance=50, quota=-1)
    users = [
        User(id="a-user-1", username="a1", email="a1@example.com", hashed_password="x", role="user", org_id=org_a.id),
        User(id="a-user-2", username="a2", email="a2@example.com", hashed_password="x", role="user", org_id=org_a.id),
        User(id="b-user-1", username="b1", email="b1@example.com", hashed_password="x", role="user", org_id=org_b.id),
    ]
    keys = [
        ApiKey(id="a-key-1", name="a-key-1", user_id="a-user-1", org_id=org_a.id),
        ApiKey(id="a-key-2", name="a-key-2", user_id="a-user-2", org_id=org_a.id),
    ]
    logs = [
        UsageLog(
            id="usage-now-1", request_id="req-1", api_key_id="a-key-1", user_id="a-user-1",
            org_id=org_a.id, model="m", upstream_model="m", charge=1.5,
            created_at=now - timedelta(days=1),
        ),
        UsageLog(
            id="usage-now-2", request_id="req-2", api_key_id="a-key-2", user_id="a-user-2",
            org_id=org_a.id, model="m", upstream_model="m", charge=2.0,
            created_at=now,
        ),
        UsageLog(
            id="usage-last-month", request_id="req-3", api_key_id="a-key-1", user_id="a-user-1",
            org_id=org_a.id, model="m", upstream_model="m", charge=100.0,
            created_at=month_start - timedelta(days=1),
        ),
    ]
    super_admin = User(id="sa", username="sa", email="sa@example.com", hashed_password="x", role="super_admin")
    db.add_all([org_a, org_b, *users, *keys, *logs, super_admin])
    await db.commit()
    return super_admin, org_a, org_b


@pytest.mark.asyncio
async def test_org_list_includes_user_key_and_month_usage(db):
    from app.api.admin.organizations import list_organizations

    super_admin, _, _ = await _seed(db)
    rows = await list_organizations(db=db, user=super_admin)
    by_name = {row.name: row for row in rows}

    assert by_name["Org A"].user_count == 2
    assert by_name["Org A"].key_count == 2
    assert by_name["Org A"].month_usage == 3.5

    assert by_name["Org B"].user_count == 1
    assert by_name["Org B"].key_count == 0
    assert by_name["Org B"].month_usage == 0.0


@pytest.mark.asyncio
async def test_org_admin_only_sees_own_org_metrics(db):
    from app.api.admin.organizations import list_organizations
    from app.models.user import User

    _, _, org_b = await _seed(db)
    org_admin = User(
        id="b-admin", username="b-admin", email="b-admin@example.com",
        hashed_password="x", role="org_admin", org_id=org_b.id,
    )
    rows = await list_organizations(db=db, user=org_admin)

    assert [row.id for row in rows] == [org_b.id]
    assert rows[0].user_count == 1
    assert rows[0].key_count == 0
    assert rows[0].month_usage == 0.0
