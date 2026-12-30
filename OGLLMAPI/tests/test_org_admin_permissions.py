import pytest
import pytest_asyncio
from fastapi import HTTPException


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


@pytest_asyncio.fixture
async def org_seed(db):
    from app.core.auth import hash_password
    from app.models.organization import Organization
    from app.models.user import User

    org = Organization(id="org-admin-scope", name="Org Admin Scope", balance=100, quota=-1, rate_limit=300)
    org_admin = User(
        id="org-admin-1",
        username="org_admin_1",
        email="org-admin-1@example.com",
        hashed_password=hash_password("Pass1234"),
        role="org_admin",
        org_id=org.id,
    )
    peer_admin = User(
        id="org-admin-2",
        username="org_admin_2",
        email="org-admin-2@example.com",
        hashed_password=hash_password("Pass1234"),
        role="org_admin",
        org_id=org.id,
    )
    member = User(
        id="member-1",
        username="member_1",
        email="member-1@example.com",
        hashed_password=hash_password("Pass1234"),
        role="user",
        org_id=org.id,
    )
    db.add_all([org, org_admin, peer_admin, member])
    await db.commit()
    return {"org": org, "org_admin": org_admin, "peer_admin": peer_admin, "member": member}


@pytest.mark.asyncio
async def test_org_admin_cannot_create_another_org_admin(db, org_seed):
    from app.api.admin.users import create_user
    from app.schemas.schemas import UserCreate

    with pytest.raises(HTTPException) as exc:
        await create_user(
            UserCreate(
                username="new_org_admin",
                email="new-org-admin@example.com",
                password="Pass1234",
                role="org_admin",
            ),
            db=db,
            user=org_seed["org_admin"],
        )

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_org_admin_can_create_regular_member_in_own_org(db, org_seed):
    from app.api.admin.users import create_user
    from app.schemas.schemas import UserCreate

    result = await create_user(
        UserCreate(
            username="new_member",
            email="new-member@example.com",
            password="Pass1234",
            role="user",
        ),
        db=db,
        user=org_seed["org_admin"],
    )

    assert result["role"] == "user"
    assert result["org_id"] == org_seed["org"].id
    assert result["has_active_key"] is False
    assert result["created_api_key"] is None


@pytest.mark.asyncio
async def test_create_user_can_return_initial_api_key(db, org_seed):
    from sqlalchemy import select

    from app.api.admin.users import create_user
    from app.models.api_key import ApiKey
    from app.schemas.schemas import UserCreate

    result = await create_user(
        UserCreate(
            username="new_member_with_key",
            email="new-member-with-key@example.com",
            password="Pass1234",
            role="user",
            create_api_key=True,
        ),
        db=db,
        user=org_seed["org_admin"],
    )

    assert result["has_active_key"] is True
    assert result["created_api_key"].startswith("sk-og-")
    assert result["created_api_key_name"] == "new_member_with_key 的密钥"

    key = (await db.execute(select(ApiKey).where(ApiKey.user_id == result["id"]))).scalar_one()
    assert key.key == result["created_api_key"]
    assert key.org_id == org_seed["org"].id
    assert key.is_active is True


@pytest.mark.asyncio
async def test_org_admin_cannot_promote_member_to_org_admin(db, org_seed):
    from app.api.admin.users import update_user
    from app.schemas.schemas import UserUpdate

    with pytest.raises(HTTPException) as exc:
        await update_user(
            org_seed["member"].id,
            UserUpdate(email="member-1@example.com", role="org_admin"),
            db=db,
            current=org_seed["org_admin"],
        )

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_org_admin_can_toggle_peer_org_admin(db, org_seed):
    from app.api.admin.users import toggle_user

    await toggle_user(
        org_seed["peer_admin"].id,
        db=db,
        current=org_seed["org_admin"],
    )

    assert org_seed["peer_admin"].is_active is False


@pytest.mark.asyncio
async def test_org_admin_can_update_peer_org_admin_profile_without_changing_role(db, org_seed):
    from app.api.admin.users import update_user
    from app.schemas.schemas import UserUpdate

    result = await update_user(
        org_seed["peer_admin"].id,
        UserUpdate(email="peer-admin-updated@example.com", role="org_admin"),
        db=db,
        current=org_seed["org_admin"],
    )

    assert result.email == "peer-admin-updated@example.com"
    assert result.role == "org_admin"


@pytest.mark.asyncio
async def test_super_admin_can_set_password_for_org_user(db, org_seed):
    """回归：编辑有组织的用户时 UserResponse 访问 organization 关系，
    必须预加载，否则异步会话抛 MissingGreenlet（曾导致编辑用户 500）"""
    from app.core.auth import hash_password
    from app.api.admin.users import update_user
    from app.models.user import User
    from app.schemas.schemas import UserUpdate

    super_admin = User(
        id="super-admin-1",
        username="super_admin_1",
        email="super-admin-1@example.com",
        hashed_password=hash_password("Pass1234"),
        role="super_admin",
    )
    db.add(super_admin)
    await db.commit()

    result = await update_user(
        org_seed["member"].id,
        UserUpdate(password="NewPass1234"),
        db=db,
        current=super_admin,
    )

    assert result.username == "member_1"
    assert result.org_name == "Org Admin Scope"


@pytest.mark.asyncio
async def test_org_admin_can_delete_own_org_admin_account(db, org_seed):
    from app.api.admin.users import delete_user

    result = await delete_user(
        org_seed["org_admin"].id,
        db=db,
        current=org_seed["org_admin"],
    )

    assert result["mode"] == "soft_deleted"
    assert org_seed["org_admin"].group == "deleted"
