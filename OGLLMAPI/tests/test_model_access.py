"""组织模型可见性测试：判定语义 + 入口强制 + 策略接口权限"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.model_access import ensure_model_visible, resolve_visibility


def _user(role="user", org_id=None, extra=None):
    return SimpleNamespace(role=role, org_id=org_id, model_allow_extra=extra)


def _org(policy=None):
    return SimpleNamespace(model_policy=policy)


def test_no_org_user_sees_all():
    assert resolve_visibility(_user("user", None), None) is None


def test_admins_see_all_regardless_of_policy():
    policy = {"mode": "custom", "allowed_model_ids": ["gpt-a"]}
    assert resolve_visibility(_user("super_admin", "org-1"), _org(policy)) is None
    assert resolve_visibility(_user("org_admin", "org-1"), _org(policy)) is None


def test_org_all_mode_sees_all():
    assert resolve_visibility(_user("user", "org-1"), _org(None)) is None
    assert resolve_visibility(_user("user", "org-1"), _org({"mode": "all"})) is None
    assert resolve_visibility(_user("user", "org-1"), _org({"mode": "weird"})) is None


def test_org_custom_baseline_union_member_extra():
    policy = {"mode": "custom", "allowed_model_ids": ["gpt-a", "gpt-b"]}
    user = _user("user", "org-1", extra=["gpt-c"])
    assert resolve_visibility(user, _org(policy)) == {"gpt-a", "gpt-b", "gpt-c"}


def test_org_custom_without_extra_is_baseline_only():
    policy = {"mode": "custom", "allowed_model_ids": ["gpt-a"]}
    assert resolve_visibility(_user("user", "org-1", extra=[]), _org(policy)) == {"gpt-a"}
    # extra 对 mode=all 无意义
    policy_all = {"mode": "all", "allowed_model_ids": ["gpt-a"]}
    assert resolve_visibility(_user("user", "org-1", extra=["gpt-x"]), _org(policy_all)) is None


def test_missing_user_or_org_falls_open():
    assert resolve_visibility(None, _org({"mode": "custom", "allowed_model_ids": ["x"]})) is None
    # 有 org_id 但组织对象缺失时，宁可放开也不误伤（默认模式与存量行为一致）
    assert resolve_visibility(_user("user", "org-1"), None) is None


@pytest.mark.asyncio
async def test_ensure_model_visible_allows_and_denies():
    org = _org({"mode": "custom", "allowed_model_ids": ["gpt-a"]})
    key_in = SimpleNamespace(user=_user("user", "org-1", extra=["gpt-c"]), organization=org)
    await ensure_model_visible(key_in, "gpt-a")
    await ensure_model_visible(key_in, "gpt-c")

    key_out = SimpleNamespace(user=_user("user", "org-1"), organization=org)
    with pytest.raises(HTTPException) as exc:
        await ensure_model_visible(key_out, "gpt-secret")
    assert exc.value.status_code == 403

    # 管理员密钥不受限
    key_admin = SimpleNamespace(user=_user("org_admin", "org-1"), organization=org)
    await ensure_model_visible(key_admin, "gpt-secret")


@pytest.mark.asyncio
async def test_policy_api_scopes_org_admin_to_own_org():
    from app.api.admin.model_policy import get_model_policy, update_member_model_extra, update_model_policy
    from app.models.organization import Organization
    from app.models.published_model import PublishedModel
    from app.models.user import User
    from app.database import Base
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    import app.api.admin.billing  # noqa: F401 注册全部模型

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as db:
        db.add_all([
            Organization(id="org-a", name="A"),
            Organization(id="org-b", name="B"),
            User(id="oa-a", username="oa_a", email="oa-a@t.cn", hashed_password="x", role="org_admin", org_id="org-a"),
            User(id="member-a", username="member_a", email="m-a@t.cn", hashed_password="x", role="user", org_id="org-a"),
            User(id="member-b", username="member_b", email="m-b@t.cn", hashed_password="x", role="user", org_id="org-b"),
            PublishedModel(id="pm-1", model_id="gpt-a", is_published=True),
            PublishedModel(id="pm-2", model_id="gpt-b", is_published=True),
        ])
        await db.commit()

        oa = SimpleNamespace(id="oa-a", role="org_admin", org_id="org-a")

        # org_admin 查看本组织：成功；指定别的组织：403
        overview = await get_model_policy(org_id=None, db=db, current=oa)
        assert overview["org_id"] == "org-a"
        assert overview["mode"] == "all"
        assert {m["model_id"] for m in overview["all_models"]} == {"gpt-a", "gpt-b"}
        with pytest.raises(HTTPException) as exc:
            await get_model_policy(org_id="org-b", db=db, current=oa)
        assert exc.value.status_code == 403

        # 更新本组织策略：去重生效
        result = await update_model_policy(
            SimpleNamespace(mode="custom", allowed_model_ids=["gpt-a", "gpt-a", "gpt-b"]),
            org_id=None, db=db, current=oa,
        )
        assert result["allowed_model_ids"] == ["gpt-a", "gpt-b"]

        # 未发布/不存在的模型：422
        with pytest.raises(HTTPException) as exc:
            await update_model_policy(
                SimpleNamespace(mode="custom", allowed_model_ids=["gpt-a", "gpt-ghost"]),
                org_id=None, db=db, current=oa,
            )
        assert exc.value.status_code == 422

        # 成员附加白名单：基线内模型自动剔除，不算"额外"
        ok = await update_member_model_extra(
            "member-a",
            SimpleNamespace(model_ids=["gpt-c", "gpt-a"]),
            org_id=None, db=db, current=oa,
        )
        assert ok["model_allow_extra"] == ["gpt-c"]
        with pytest.raises(HTTPException) as exc:
            await update_member_model_extra("member-b", SimpleNamespace(model_ids=["gpt-c"]), org_id=None, db=db, current=oa)
        assert exc.value.status_code == 404

        # 普通用户无权管理
        with pytest.raises(HTTPException) as exc:
            await get_model_policy(org_id=None, db=db, current=SimpleNamespace(id="m", role="user", org_id="org-a"))
        assert exc.value.status_code == 403

    await engine.dispose()


def test_migration_statements_registered():
    """迁移清单必须包含新列，保证存量库（含生产）升级后可用"""
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "app/database.py").read_text(encoding="utf-8")
    assert "ALTER TABLE users ADD COLUMN IF NOT EXISTS model_allow_extra JSON" in src
    assert "ALTER TABLE organizations ADD COLUMN IF NOT EXISTS model_policy JSON" in src
