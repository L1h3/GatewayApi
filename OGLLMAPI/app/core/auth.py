from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from fastapi import Depends, HTTPException, Request, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import logging

from app.config import get_settings, now_shanghai
from app.database import get_db
from app.core.logging import set_log_context
from app.models.api_key import ApiKey
from app.models.user import User

logger = logging.getLogger(__name__)
settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ORG_ADMIN = "org_admin"
ROLE_USER = "user"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = now_shanghai() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def get_request_client_ip(request: Request | None) -> str:
    """获取请求真实来源 IP，仅信任配置中的反向代理。"""
    if not request:
        return ""

    client_ip = request.client.host if request.client else ""
    trusted = {s.strip() for s in settings.TRUSTED_PROXIES.split(",") if s.strip()}
    if client_ip in trusted:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            ips = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
            for ip in reversed(ips):
                if ip not in trusted:
                    return ip
    return client_ip


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
) -> User:
    """从JWT token中获取当前用户"""
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未提供认证信息")
    try:
        payload = jwt.decode(credentials.credentials, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        user_id: str = payload.get("sub")
        session_nonce: str | None = payload.get("session_nonce")
        if user_id is None:
            raise HTTPException(status_code=401, detail="无效的token")
    except JWTError:
        raise HTTPException(status_code=401, detail="无效的token")

    result = await db.execute(
        select(User).where(User.id == user_id).options(selectinload(User.organization))
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="用户不存在或已禁用")
    if not session_nonce or session_nonce != user.session_nonce:
        raise HTTPException(status_code=401, detail="账号已在其他地方登录，当前会话已失效，请重新登录")
    set_log_context(user_id=user.id, org_id=user.org_id, role=user.role)
    if request:
        request.state.user_id = user.id
        request.state.org_id = user.org_id
        request.state.role = user.role
    return user


# ============ 权限守卫 ============

async def require_super_admin(user: User = Depends(get_current_user)) -> User:
    """要求超级管理员权限"""
    if user.role != ROLE_SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="需要超级管理员权限")
    return user


async def require_org_admin(user: User = Depends(get_current_user)) -> User:
    """要求组织管理员或超级管理员权限"""
    if user.role not in (ROLE_SUPER_ADMIN, ROLE_ORG_ADMIN):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def is_super_admin(user: User) -> bool:
    return user.role == ROLE_SUPER_ADMIN


def is_org_admin(user: User) -> bool:
    return user.role == ROLE_ORG_ADMIN


def can_access_org(user: User, org_id: str) -> bool:
    """检查用户是否有权访问指定组织的数据"""
    if is_super_admin(user):
        return True
    if is_org_admin(user) and user.org_id == org_id:
        return True
    return False


# ============ API Key 认证 ============

async def authenticate_api_key(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
) -> ApiKey:
    """通过 API Key 认证(用于 /v1/* 接口)"""
    # OpenAI compatible clients usually send Authorization: Bearer.
    # Anthropic compatible clients often send x-api-key instead.
    token = credentials.credentials if credentials else ""
    if not token and request:
        token = (request.headers.get("x-api-key") or "").strip()

    if not token:
        raise HTTPException(status_code=401, detail="未提供API Key")

    result = await db.execute(
        select(ApiKey)
        .where(ApiKey.key == token, ApiKey.is_active == True)
        .options(selectinload(ApiKey.organization), selectinload(ApiKey.user))
    )
    api_key = result.scalar_one_or_none()

    if not api_key:
        raise HTTPException(status_code=401, detail="无效的API Key")

    if api_key.expires_at and api_key.expires_at < now_shanghai():
        raise HTTPException(status_code=401, detail="API Key已过期")

    # 检查用户是否活跃
    if api_key.user and not api_key.user.is_active:
        raise HTTPException(status_code=403, detail="用户已被禁用")

    # 检查组织是否活跃
    if api_key.organization and not api_key.organization.is_active:
        raise HTTPException(status_code=403, detail="所属组织已被禁用")

    # 检查 Key 额度
    if api_key.quota > 0 and api_key.used_amount >= api_key.quota:
        raise HTTPException(status_code=429, detail="API Key额度已用完")

    # 检查余额：所有角色统一受余额约束，避免 super_admin API Key 绕过计费控制
    # free 模式不检查余额
    charge_mode = getattr(api_key, "charge_mode", "auto") or "auto"
    if api_key.user and charge_mode != "free":
        if api_key.organization:
            if api_key.organization.balance <= 0:
                raise HTTPException(status_code=429, detail="平台组织账户余额不足，请充值后再试")
        elif api_key.user.balance <= 0:
            raise HTTPException(status_code=429, detail="平台个人账户余额不足，请充值后再试")

    # IP 白名单检查
    if api_key.allowed_ips and request:
        real_ip = get_request_client_ip(request)
        if real_ip not in api_key.allowed_ips:
            logger.warning(f"API Key {api_key.id} IP whitelist rejected: {real_ip}")
            raise HTTPException(status_code=403, detail="访问被拒绝：IP不在白名单内")

    # 更新最后使用时间 — 用独立 SQL UPDATE 避免在请求级 session 中持有行锁
    # （ORM 属性赋值会在 session flush 时锁行，直到请求结束才 commit，阻塞并发请求）
    from sqlalchemy import update as sa_update
    await db.execute(
        sa_update(ApiKey).where(ApiKey.id == api_key.id)
        .values(last_used_at=now_shanghai())
    )
    await db.commit()

    set_log_context(
        api_key_id=api_key.id,
        user_id=api_key.user_id,
        org_id=api_key.org_id,
        role=getattr(api_key.user, "role", None),
    )
    if request:
        request.state.api_key_id = api_key.id
        request.state.user_id = api_key.user_id
        request.state.org_id = api_key.org_id
        request.state.role = getattr(api_key.user, "role", None)

    return api_key
