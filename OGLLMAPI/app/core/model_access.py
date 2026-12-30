"""组织模型可见性判定

语义：成员可见模型 = 组织基线 ∪ 个人附加白名单
- organizations.model_policy: {"mode": "all"|"custom", "allowed_model_ids": [model_id...]}，NULL/缺省视为 all
- users.model_allow_extra: [model_id...]，仅在 mode=custom 时生效（all 下本就全部可见）
- super_admin / org_admin 不受限（管理员需完整视野做管理与测试）
- 无组织个人用户不受限（维持既有全量可见行为）
判定结果 None 表示"不限制"，非 None 的集合表示"仅这些 model_id 可见"。
"""
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.user import User

ORG_ADMIN_ROLE = "org_admin"


def _org_policy_mode(policy: dict | None) -> str:
    if not isinstance(policy, dict):
        return "all"
    mode = str(policy.get("mode") or "all").strip().lower()
    return mode if mode in ("all", "custom") else "all"


def _org_allowed_ids(policy: dict | None) -> list[str]:
    if not isinstance(policy, dict):
        return []
    values = policy.get("allowed_model_ids")
    if not isinstance(values, list):
        return []
    return [str(v) for v in values if v]


def _user_extra_ids(user: User) -> list[str]:
    values = getattr(user, "model_allow_extra", None)
    if not isinstance(values, list):
        return []
    return [str(v) for v in values if v]


def resolve_visibility(user: User | None, organization: Organization | None) -> set[str] | None:
    """按用户与其组织解析可见模型集合；None 表示不限制（同步纯函数，便于测试）"""
    if user is None:
        return None
    # 防御式读取角色：测试中常见缺字段的 mock 用户
    role = getattr(user, "role", None)
    if role == "super_admin" or role == ORG_ADMIN_ROLE:
        return None
    if not getattr(user, "org_id", None) or organization is None:
        return None
    if _org_policy_mode(organization.model_policy) == "all":
        return None
    return set(_org_allowed_ids(organization.model_policy)) | set(_user_extra_ids(user))


async def get_visible_model_ids(db: AsyncSession, user: User | None) -> set[str] | None:
    """异步入口：查组织后解析；用户无组织时跳过查询"""
    if user is None:
        return None
    if getattr(user, "role", None) in ("super_admin", ORG_ADMIN_ROLE):
        return None
    if not getattr(user, "org_id", None):
        return None
    org = await db.get(Organization, user.org_id)
    return resolve_visibility(user, org)


async def ensure_model_visible(api_key, model_name: str) -> None:
    """/v1 调用入口的强制校验：不可见模型返回 403。
    判定纯用 authenticate_api_key 预加载的 user/organization 关系，零额外查询"""
    user = getattr(api_key, "user", None)
    organization = getattr(api_key, "organization", None)
    visible = resolve_visibility(user, organization)
    if visible is not None and model_name not in visible:
        raise HTTPException(status_code=403, detail=f"模型 {model_name} 未对你的组织开放")
