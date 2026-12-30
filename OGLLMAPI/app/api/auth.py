import hashlib
import json
import uuid
from typing import Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, func, cast, Date, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.auth import (
    verify_password,
    hash_password,
    create_access_token,
    get_current_user,
    get_request_client_ip,
    is_super_admin,
    is_org_admin,
)
from app.core.onboarding_gift import grant_user_experience_gift, ensure_user_experience_gift
from app.core.distribution import bind_user_to_ref_code
from app.core.distribution_access import build_distribution_access_context
from app.core.invitations import create_invitation_for_register
from app.core.register_verification import (
    normalize_email,
    prepare_password_reset_code_request,
    prepare_register_code_request,
    send_password_reset_code,
    send_register_code,
    verify_password_reset_code,
    verify_register_code,
)
from app.core.rate_limiter import check_rate_limit
from app.models.user import User
from app.models.config import AuditLog
from app.models.api_key import ApiKey
from app.models.config import SystemConfig
from app.models.feedback import FeedbackItem
from app.models.system_notice import SystemNotice
from app.schemas.schemas import (
    LoginRequest,
    LoginResponse,
    PasswordResetCodeRequest,
    PasswordResetRequest,
    RegisterCodeRequest,
    RegisterRequest,
    UserResponse,
)
from app.config import get_settings, now_shanghai, serialize_shanghai_datetime

router = APIRouter(prefix="/auth", tags=["认证"])
SECURITY_LOG_ACTIONS = ("login", "change_password", "reset_password")
settings = get_settings()
ANONYMOUS_AUDIT_USER_ID = "00000000-0000-0000-0000-000000000000"
ANONYMOUS_AUDIT_USERNAME = "anonymous"
PASSWORD_RESET_SENT_MESSAGE = "验证码已发送，请查收邮箱"
PASSWORD_RESET_EMAIL_NOT_FOUND_MESSAGE = "该邮箱未注册，请确认后再试"
PASSWORD_RESET_ACCOUNT_DISABLED_MESSAGE = "该邮箱对应账号已停用，请联系管理员"
LOGIN_CREDENTIALS_INVALID_MESSAGE = "邮箱/用户名或密码错误"


def _email_hash(email: str | None) -> str | None:
    if not email:
        return None
    return hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()[:16]


def _email_domain(email: str | None) -> str | None:
    if not email or "@" not in email:
        return None
    return normalize_email(email).split("@", 1)[1]


def _role_name(role: str | None) -> str:
    return {
        "super_admin": "超级管理员",
        "org_admin": "组织管理员",
        "user": "用户",
    }.get(role or "", "对方")


def _feedback_counterpart(item: FeedbackItem, current_user_id: str) -> tuple[str, str]:
    if item.sender_user_id == current_user_id:
        return item.recipient_username, item.recipient_role
    return item.sender_username, item.sender_role


def _feedback_preview(item: FeedbackItem) -> str:
    raw = (item.last_message_content or item.reply_content or item.content or "").strip()
    if not raw:
        return ""
    return raw if len(raw) <= 36 else f"{raw[:36]}..."


def _serialize_feedback_notification(item: FeedbackItem, current_user_id: str) -> dict:
    counterpart_name, counterpart_role = _feedback_counterpart(item, current_user_id)
    counterpart_label = _role_name(counterpart_role)
    created_at = item.last_message_at or item.replied_at or item.created_at or now_shanghai()
    created_at_value = created_at.isoformat()
    preview = _feedback_preview(item)

    if item.recipient_user_id == current_user_id:
        if item.status == "closed":
            title = "反馈已处理"
            message = f"{counterpart_label} {counterpart_name} 已处理并关闭「{item.subject}」"
            level = "info"
            category = "notice"
        elif int(getattr(item, "message_count", 0) or 0) <= 1:
            title = "收到管理员反馈" if counterpart_role in {"super_admin", "org_admin"} else "收到新反馈"
            message = f"{counterpart_label} {counterpart_name} 向你发来反馈「{item.subject}」"
            level = "warning"
            category = "alert"
        else:
            title = "反馈有新消息"
            message = f"{counterpart_label} {counterpart_name} 更新了反馈「{item.subject}」"
            level = "warning"
            category = "alert"
    else:
        if item.status == "closed":
            title = "反馈已处理"
            message = f"{counterpart_label} {counterpart_name} 已处理并关闭「{item.subject}」"
        else:
            title = "反馈有新回复"
            message = f"{counterpart_label} {counterpart_name} 回复了你的反馈「{item.subject}」"
        level = "info"
        category = "notice"

    if preview:
        message = f"{message}：{preview}"

    return {
        "id": item.id,
        "source": "feedback",
        "event_key": f"{item.id}:{created_at_value}",
        "type": level,
        "category": category,
        "title": title,
        "message": message,
        "action_path": f"/feedback?id={item.id}",
        "created_at": created_at_value,
        "feedback_id": item.id,
        "feedback_status": item.status,
        "feedback_subject": item.subject,
    }


def _config_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def _config_float(value: str | None, default: float = 10.0) -> float:
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


async def _get_balance_notice_config(db: AsyncSession) -> dict:
    result = await db.execute(
        select(SystemConfig).where(
            SystemConfig.key.in_(
                [
                    "alert_low_balance_enabled",
                    "alert_low_balance",
                    "alert_user_low_balance_enabled",
                    "alert_user_low_balance",
                ]
            )
        )
    )
    rows = {item.key: item.value for item in result.scalars().all()}
    return {
        "org_enabled": _config_bool(rows.get("alert_low_balance_enabled"), True),
        "org_threshold": _config_float(rows.get("alert_low_balance"), 10.0),
        "user_enabled": _config_bool(rows.get("alert_user_low_balance_enabled"), True),
        "user_threshold": _config_float(rows.get("alert_user_low_balance"), 10.0),
    }


def _build_balance_notification(user: User, config: dict, now: datetime) -> dict | None:
    if user.org_id:
        if not config["org_enabled"]:
            return None
        org_balance = float(getattr(user.organization, "balance", 0) or 0)
        threshold = float(config["org_threshold"])
        if org_balance > threshold:
            return None
        can_recharge = user.role in {"org_admin", "super_admin"}
        message = f"当前组织余额 ¥{org_balance:.2f}，低于告警阈值 ¥{threshold:.2f}"
        if can_recharge:
            message += "，请及时充值以避免服务中断"
        else:
            message += "，请联系组织管理员充值以避免服务中断"
        return {
            "type": "warning",
            "category": "alert",
            "title": "组织余额不足",
            "message": message,
            "action_path": "/payment" if can_recharge else None,
            "created_at": now.isoformat(),
        }

    if user.role != "user" or not config["user_enabled"]:
        return None
    user_balance = float(user.balance or 0)
    threshold = float(config["user_threshold"])
    if user_balance > threshold:
        return None
    return {
        "type": "warning",
        "category": "alert",
        "title": "个人余额不足",
        "message": f"当前余额 ¥{user_balance:.2f}，低于告警阈值 ¥{threshold:.2f}，请及时充值以避免服务中断",
        "action_path": "/payment",
        "created_at": now.isoformat(),
    }


def _find_user_by_email_stmt(email: str):
    normalized = normalize_email(email)
    return select(User).where(func.lower(func.trim(User.email)) == normalized)


def _write_register_audit_log(
    db: AsyncSession,
    *,
    action: str,
    request: Request | None,
    result: str,
    email: str | None = None,
    user: User | None = None,
    target_id: str | None = None,
    target_name: str | None = None,
    target_type: str = "register",
    extra: dict | None = None,
):
    detail = {
        "result": result,
        "email_hash": _email_hash(email),
        "email_domain": _email_domain(email),
    }
    ua = request.headers.get("user-agent", "") if request else ""
    if ua:
        detail["ua"] = ua[:160]
    if extra:
        detail.update({k: v for k, v in extra.items() if v is not None})

    db.add(AuditLog(
        user_id=user.id if user else ANONYMOUS_AUDIT_USER_ID,
        username=user.username if user else ANONYMOUS_AUDIT_USERNAME,
        action=action,
        target_type=target_type,
        target_id=target_id or (user.id if user else None),
        target_name=target_name or (user.username if user else None),
        detail=json.dumps(detail, ensure_ascii=False),
        ip=get_request_client_ip(request) or None,
    ))


async def _allow_self_register(db: AsyncSession) -> bool:
    cfg = await db.execute(select(SystemConfig).where(SystemConfig.key == "allow_register"))
    allow_cfg = cfg.scalar_one_or_none()
    return bool(allow_cfg and allow_cfg.value.lower() == "true")


def _email_service_configured() -> bool:
    return bool(
        settings.SMTP_HOST.strip()
        and settings.SMTP_USERNAME.strip()
        and settings.SMTP_PASSWORD
        and (settings.SMTP_FROM_EMAIL or settings.SMTP_USERNAME).strip()
    )


@router.post("/login", response_model=LoginResponse)
async def login(data: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    # 登录限流: 同一 IP 每分钟最多 10 次
    client_ip = get_request_client_ip(request) or "unknown"
    allowed = await check_rate_limit(f"login:{client_ip}", 10, window=60)
    if not allowed:
        raise HTTPException(status_code=429, detail="登录尝试过于频繁，请稍后重试")

    login_identifier = (data.username or "").strip()
    user = None
    if login_identifier:
        if "@" in login_identifier:
            result = await db.execute(_find_user_by_email_stmt(login_identifier))
            user = result.scalar_one_or_none()
        if not user:
            result = await db.execute(select(User).where(User.username == login_identifier))
            user = result.scalar_one_or_none()

    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail=LOGIN_CREDENTIALS_INVALID_MESSAGE)

    if not user.is_active:
        raise HTTPException(status_code=403, detail="用户已被禁用")

    # 单会话策略：每次登录都刷新会话标识，旧 token 立即失效
    user.session_nonce = str(uuid.uuid4())
    await db.flush()
    token = create_access_token({"sub": user.id, "role": user.role, "session_nonce": user.session_nonce})

    # 记录登录审计日志
    ua = request.headers.get("user-agent", "")
    login_detail = f"角色: {user.role}"
    if user.org_id:
        login_detail += f", 组织ID: {user.org_id}"
    if ua:
        # 提取浏览器简要信息
        browser = ua[:120] if len(ua) > 120 else ua
        login_detail += f", UA: {browser}"
    db.add(AuditLog(
        user_id=user.id, username=user.username,
        action="login", target_type="user", target_name=user.username,
        detail=login_detail,
        ip=client_ip,
    ))

    return LoginResponse(access_token=token)


@router.get("/register-status")
async def register_status(db: AsyncSession = Depends(get_db)):
    """公开接口：查询是否开放自助注册"""
    return {"allow_register": await _allow_self_register(db), "email_verification_required": True}


@router.post("/register/send-code")
async def register_send_code(
    data: RegisterCodeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """发送注册邮箱验证码"""
    if not await _allow_self_register(db):
        _write_register_audit_log(
            db,
            action="register_send_code",
            request=request,
            result="register_closed",
            email=data.email,
        )
        raise HTTPException(status_code=403, detail="自助注册已关闭，请联系管理员创建账号")

    email = normalize_email(data.email)
    client_ip = get_request_client_ip(request) or "unknown"
    existing_email = await db.execute(_find_user_by_email_stmt(email))
    if existing_email.scalar_one_or_none():
        try:
            await prepare_register_code_request(
                email,
                client_ip,
                check_cooldown=False,
                reserve_cooldown=False,
            )
        except HTTPException as exc:
            _write_register_audit_log(
                db,
                action="register_send_code",
                request=request,
                result="rate_limited" if exc.status_code == 429 else "send_guard_rejected",
                email=email,
                extra={"status_code": exc.status_code},
            )
            raise

        _write_register_audit_log(
            db,
            action="register_send_code",
            request=request,
            result="duplicate_email",
            email=email,
        )
        raise HTTPException(status_code=400, detail="该邮箱已注册，请更换其他邮箱")

    try:
        cooldown_seconds = await prepare_register_code_request(email, client_ip)
    except HTTPException as exc:
        _write_register_audit_log(
            db,
            action="register_send_code",
            request=request,
            result="rate_limited" if exc.status_code == 429 else "send_guard_rejected",
            email=email,
            extra={"status_code": exc.status_code},
        )
        raise

    try:
        await send_register_code(email, client_ip, limits_checked=True)
    except HTTPException as exc:
        _write_register_audit_log(
            db,
            action="register_send_code",
            request=request,
            result="send_failed",
            email=email,
            extra={"status_code": exc.status_code},
        )
        raise

    _write_register_audit_log(
        db,
        action="register_send_code",
        request=request,
        result="sent",
        email=email,
        extra={"cooldown_seconds": cooldown_seconds},
    )
    return {"message": "如果该邮箱可用于注册，验证码已发送，请查收邮箱", "cooldown_seconds": cooldown_seconds}


@router.post("/password-reset/send-code")
async def password_reset_send_code(
    data: PasswordResetCodeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """发送找回密码邮箱验证码。邮箱必须属于可用账号。"""
    if not _email_service_configured():
        raise HTTPException(status_code=503, detail="邮箱验证码服务未配置")

    email = normalize_email(data.email)
    client_ip = get_request_client_ip(request) or "unknown"

    user_result = await db.execute(_find_user_by_email_stmt(email))
    user = user_result.scalar_one_or_none()
    if not user:
        _write_register_audit_log(
            db,
            action="password_reset_send_code",
            request=request,
            result="email_not_registered",
            email=email,
            target_type="password_reset",
        )
        raise HTTPException(status_code=400, detail=PASSWORD_RESET_EMAIL_NOT_FOUND_MESSAGE)

    if not user.is_active or user.group == "deleted":
        _write_register_audit_log(
            db,
            action="password_reset_send_code",
            request=request,
            result="inactive_or_deleted",
            email=email,
            user=user,
            target_type="password_reset",
        )
        raise HTTPException(status_code=400, detail=PASSWORD_RESET_ACCOUNT_DISABLED_MESSAGE)

    try:
        cooldown_seconds = await prepare_password_reset_code_request(email, client_ip)
    except HTTPException as exc:
        _write_register_audit_log(
            db,
            action="password_reset_send_code",
            request=request,
            result="rate_limited" if exc.status_code == 429 else "send_guard_rejected",
            email=email,
            target_type="password_reset",
            extra={"status_code": exc.status_code},
        )
        raise

    try:
        await send_password_reset_code(email, client_ip, limits_checked=True)
    except HTTPException as exc:
        _write_register_audit_log(
            db,
            action="password_reset_send_code",
            request=request,
            result="send_failed",
            email=email,
            user=user,
            target_type="password_reset",
            extra={"status_code": exc.status_code},
        )
        raise

    _write_register_audit_log(
        db,
        action="password_reset_send_code",
        request=request,
        result="sent",
        email=email,
        user=user,
        target_type="password_reset",
        extra={"cooldown_seconds": cooldown_seconds},
    )
    return {"message": PASSWORD_RESET_SENT_MESSAGE, "cooldown_seconds": cooldown_seconds}


@router.post("/password-reset")
async def password_reset(
    data: PasswordResetRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """通过邮箱验证码重置登录密码。"""
    email = normalize_email(data.email)
    client_ip = get_request_client_ip(request) or "unknown"

    user_result = await db.execute(_find_user_by_email_stmt(email))
    user = user_result.scalar_one_or_none()
    if not user:
        _write_register_audit_log(
            db,
            action="password_reset",
            request=request,
            result="email_not_registered",
            email=email,
            target_type="password_reset",
        )
        raise HTTPException(status_code=400, detail=PASSWORD_RESET_EMAIL_NOT_FOUND_MESSAGE)

    if not user.is_active or user.group == "deleted":
        _write_register_audit_log(
            db,
            action="password_reset",
            request=request,
            result="inactive_or_deleted",
            email=email,
            user=user,
            target_type="password_reset",
        )
        raise HTTPException(status_code=400, detail=PASSWORD_RESET_ACCOUNT_DISABLED_MESSAGE)

    allowed = await check_rate_limit(
        f"password_reset_attempt_ip:{client_ip}",
        settings.REGISTER_ATTEMPT_LIMIT_PER_IP_HOUR,
        window=3600,
    )
    if not allowed:
        _write_register_audit_log(
            db,
            action="password_reset",
            request=request,
            result="rate_limited_ip",
            email=email,
            target_type="password_reset",
        )
        raise HTTPException(status_code=429, detail="当前 IP 密码重置尝试过于频繁，请稍后重试")

    allowed = await check_rate_limit(
        f"password_reset_attempt_email:{email}",
        settings.REGISTER_ATTEMPT_LIMIT_PER_EMAIL_HOUR,
        window=3600,
    )
    if not allowed:
        _write_register_audit_log(
            db,
            action="password_reset",
            request=request,
            result="rate_limited_email",
            email=email,
            target_type="password_reset",
        )
        raise HTTPException(status_code=429, detail="该邮箱密码重置尝试过于频繁，请稍后重试")

    try:
        await verify_password_reset_code(email, data.verification_code)
    except HTTPException:
        _write_register_audit_log(
            db,
            action="password_reset",
            request=request,
            result="invalid_verification_code",
            email=email,
            target_type="password_reset",
        )
        raise

    user.hashed_password = hash_password(data.new_password)
    user.session_nonce = str(uuid.uuid4())
    db.add(AuditLog(
        user_id=user.id,
        username=user.username,
        action="reset_password",
        target_type="user",
        target_id=user.id,
        target_name=user.username,
        detail="用户通过邮箱验证码重置了登录密码",
        ip=client_ip,
    ))
    await db.flush()
    return {"message": "密码已重置，请使用新密码登录"}


@router.post("/register")
async def register(data: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """外部用户自助注册，自动创建默认 API Key（仅此时返回明文 Key，请妥善保存）"""
    # 检查是否开放自助注册
    if not await _allow_self_register(db):
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="register_closed",
            email=data.email,
        )
        raise HTTPException(status_code=403, detail="自助注册已关闭，请联系管理员创建账号")

    if not data.accepted_terms or not data.accepted_privacy:
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="legal_consent_missing",
            email=data.email,
            extra={
                "accepted_terms": bool(data.accepted_terms),
                "accepted_privacy": bool(data.accepted_privacy),
            },
        )
        raise HTTPException(status_code=400, detail="请先阅读并同意用户服务协议和隐私政策")

    client_ip = get_request_client_ip(request) or "unknown"
    allowed = await check_rate_limit(
        f"register_attempt_ip:{client_ip}",
        settings.REGISTER_ATTEMPT_LIMIT_PER_IP_HOUR,
        window=3600,
    )
    if not allowed:
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="rate_limited_ip",
            email=data.email,
        )
        raise HTTPException(status_code=429, detail="当前 IP 注册尝试过于频繁，请稍后重试")

    email = normalize_email(data.email)
    allowed = await check_rate_limit(
        f"register_attempt_email:{email}",
        settings.REGISTER_ATTEMPT_LIMIT_PER_EMAIL_HOUR,
        window=3600,
    )
    if not allowed:
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="rate_limited_email",
            email=email,
        )
        raise HTTPException(status_code=429, detail="该邮箱注册尝试过于频繁，请稍后重试")

    existing = await db.execute(select(User).where(User.username == data.username))
    if existing.scalar_one_or_none():
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="duplicate_username",
            email=email,
            extra={"username": data.username},
        )
        raise HTTPException(status_code=400, detail="用户名已存在")

    existing_email = await db.execute(_find_user_by_email_stmt(email))
    if existing_email.scalar_one_or_none():
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="duplicate_email",
            email=email,
            extra={"username": data.username},
        )
        raise HTTPException(status_code=400, detail="邮箱已被使用")

    try:
        await verify_register_code(email, data.verification_code)
    except HTTPException:
        _write_register_audit_log(
            db,
            action="self_register",
            request=request,
            result="invalid_verification_code",
            email=email,
            extra={"username": data.username},
        )
        raise

    user = User(
        id=str(uuid.uuid4()),
        username=data.username,
        email=email,
        hashed_password=hash_password(data.password),
        role="user",
        session_nonce=str(uuid.uuid4()),
    )
    db.add(user)
    await db.flush()
    gifted_amount = await grant_user_experience_gift(
        db,
        user,
        operator="self_register",
        remark="自助注册体验金",
    )

    # 自动创建默认 API Key（使用系统设置的默认值）
    from app.core.billing import get_default_rpm, get_default_quota
    rpm = await get_default_rpm()
    quota = await get_default_quota()
    default_key = ApiKey(
        id=str(uuid.uuid4()),
        name=f"{data.username} 的密钥",
        user_id=user.id,
        rate_limit=rpm,
        quota=quota,
    )
    db.add(default_key)
    await db.flush()
    if data.accepted_terms or data.accepted_privacy:
        ua = request.headers.get("user-agent", "") if request else ""
        db.add(AuditLog(
            user_id=user.id,
            username=user.username,
            action="legal_consent",
            target_type="user",
            target_id=user.id,
            target_name=user.username,
            detail=json.dumps({
                "accepted_terms": bool(data.accepted_terms),
                "accepted_privacy": bool(data.accepted_privacy),
                "legal_versions": data.legal_versions or {},
                "source": "register",
                "ua": ua[:160] if ua else None,
            }, ensure_ascii=False),
            ip=client_ip,
        ))
    attribution = None
    invite_relation = None
    invite_reward = None
    if data.ref_code:
        attribution = await bind_user_to_ref_code(
            db,
            user_id=user.id,
            ref_code=data.ref_code,
            operator="self_register",
            reason="用户通过推广链接注册并自动归因",
            bind_type="auto_register",
        )
        if not attribution:
            _write_register_audit_log(
                db,
                action="self_register_ref_code",
                request=request,
                result="invalid_or_inactive_ref_code",
                email=email,
                user=user,
                target_id=user.id,
                target_name=user.username,
                extra={"ref_code": data.ref_code},
            )
    if data.invite_code:
        invite_relation, invite_reward = await create_invitation_for_register(
            db,
            invitee=user,
            invite_code=data.invite_code,
            request=request,
            device_fingerprint_hash=data.device_fingerprint_hash,
            operator="self_register",
        )
        if not invite_relation:
            _write_register_audit_log(
                db,
                action="self_register_invite_code",
                request=request,
                result="invalid_or_inactive_invite_code",
                email=email,
                user=user,
                target_id=user.id,
                target_name=user.username,
                extra={"invite_code": data.invite_code},
            )
    _write_register_audit_log(
        db,
        action="self_register",
        request=request,
        result="success",
        email=email,
        user=user,
        target_id=user.id,
        target_name=user.username,
        extra={
            "gifted_amount": gifted_amount,
            "api_key_id": default_key.id,
            "ref_code": data.ref_code,
            "attribution_bound": bool(attribution),
            "invite_code": data.invite_code,
            "invite_relation_created": bool(invite_relation),
            "invite_reward_status": invite_reward.status if invite_reward else None,
            "invite_reward_amount": invite_reward.amount_snapshot if invite_reward else 0,
        },
    )
    await db.commit()

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "balance": user.balance,
        "gifted_amount": gifted_amount,
        "created_at": user.created_at,
        "initial_api_key": default_key.key,  # 仅注册时返回，之后不再可见
    }


class ProfileUpdate(BaseModel):
    email: Optional[str] = None
    old_password: Optional[str] = None
    new_password: Optional[str] = Field(None, min_length=8)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            from app.schemas.schemas import _validate_email_basic
            return _validate_email_basic(v)
        return v

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            from app.schemas.schemas import _validate_password_strength
            return _validate_password_strength(v)
        return v


@router.put("/profile", response_model=UserResponse)
async def update_profile(
    data: ProfileUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """用户自助修改邮箱 / 密码（修改密码需提供旧密码）"""
    if data.new_password:
        if not data.old_password:
            raise HTTPException(status_code=400, detail="修改密码需要提供当前密码")
        if not verify_password(data.old_password, user.hashed_password):
            raise HTTPException(status_code=400, detail="当前密码不正确")
        user.hashed_password = hash_password(data.new_password)

        # 记录密码变更审计日志
        db.add(AuditLog(
            user_id=user.id, username=user.username,
            action="change_password", target_type="user", target_name=user.username,
            detail="用户修改了登录密码",
            ip=get_request_client_ip(request) or None,
        ))

    if "email" in data.model_fields_set:
        if data.email is None:
            raise HTTPException(status_code=400, detail="邮箱不能为空")
        email = normalize_email(data.email)
        existing_email = await db.execute(
            _find_user_by_email_stmt(email).where(User.id != user.id)
        )
        if existing_email.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="邮箱已被使用")
        user.email = email

    await db.flush()
    return UserResponse(
        id=user.id, username=user.username, email=user.email, role=user.role,
        distribution_role=user.distribution_role,
        org_id=user.org_id, org_name=user.organization.name if user.organization else None,
        balance=user.balance,
        org_balance=user.organization.balance if user.organization else None,
        org_quota=user.organization.quota if user.organization else None,
        is_active=user.is_active, created_at=user.created_at,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 组织普通成员不能自行创建密钥，由管理员分发
    can_create_key = not (user.org_id and user.role == "user")
    if user.role == "user" and not user.org_id:
        await ensure_user_experience_gift(
            db,
            user,
            operator="system",
            remark="登录时补发体验金",
        )

    distribution_access = await build_distribution_access_context(db, user)
    return UserResponse(
        id=user.id, username=user.username, email=user.email, role=user.role,
        distribution_role=user.distribution_role,
        org_id=user.org_id, org_name=user.organization.name if user.organization else None,
        balance=user.balance,
        org_balance=user.organization.balance if user.organization else None,
        org_quota=user.organization.quota if user.organization else None,
        is_active=user.is_active, can_create_key=can_create_key,
        distribution_roles=distribution_access.role_assignments,
        distribution_permissions=distribution_access.permissions_dict(),
        created_at=user.created_at,
    )


# ─── 安全日志 ──────────────────────────────────────────────────────────────────

@router.get("/security-logs")
async def get_security_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """获取安全日志，按角色过滤可见范围"""
    query = (
        select(AuditLog)
        .where(AuditLog.action.in_(SECURITY_LOG_ACTIONS))
        .order_by(AuditLog.created_at.desc())
    )

    # 按角色过滤
    if is_super_admin(user):
        pass  # 全部记录
    elif is_org_admin(user) and user.org_id:
        # 查询组织内所有用户的记录
        org_user_ids = select(User.id).where(User.org_id == user.org_id)
        query = query.where(AuditLog.user_id.in_(org_user_ids))
    else:
        query = query.where(AuditLog.user_id == user.id)

    if start_date:
        query = query.where(AuditLog.created_at >= start_date)
    if end_date:
        query = query.where(AuditLog.created_at <= end_date)

    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    logs = result.scalars().all()

    return [
        {
            "action": l.action,
            "target_type": l.target_type,
            "target_name": l.target_name,
            "detail": l.detail,
            "ip": l.ip,
            "created_at": serialize_shanghai_datetime(l.created_at),
        }
        for l in logs
    ]


# ─── 通知中心 ──────────────────────────────────────────────────────────────────

@router.get("/notifications")
async def get_notifications(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """动态生成用户通知"""
    notifications = []
    now = now_shanghai()

    # 1. 余额不足提醒。这里复用告警中心里的开关和阈值，避免通知与规则口径不一致。
    balance_notice = _build_balance_notification(user, await _get_balance_notice_config(db), now)
    if balance_notice:
        notifications.append(balance_notice)

    # 2. API Key 即将过期（7天内）
    key_result = await db.execute(
        select(ApiKey).where(
            ApiKey.user_id == user.id,
            ApiKey.is_active == True,
            ApiKey.expires_at != None,
            ApiKey.expires_at <= now + timedelta(days=7),
            ApiKey.expires_at > now,
        )
    )
    expiring_keys = key_result.scalars().all()
    for key in expiring_keys:
        days_left = (key.expires_at - now).days
        notifications.append({
            "type": "warning",
            "category": "alert",
            "title": "密钥即将过期",
            "message": f"密钥「{key.name}」将在 {days_left} 天后过期，请及时更新",
            "action_path": "/keys",
            "created_at": now.isoformat(),
        })

    feedback_last_message_at = func.coalesce(
        FeedbackItem.last_message_at,
        FeedbackItem.replied_at,
        FeedbackItem.created_at,
    )
    feedback_result = await db.execute(
        select(FeedbackItem).where(
            or_(
                and_(
                    FeedbackItem.sender_user_id == user.id,
                    FeedbackItem.last_sender_user_id != None,
                    FeedbackItem.last_sender_user_id != user.id,
                    or_(
                        FeedbackItem.sender_last_read_at == None,
                        FeedbackItem.sender_last_read_at < feedback_last_message_at,
                    ),
                ),
                and_(
                    FeedbackItem.recipient_user_id == user.id,
                    FeedbackItem.last_sender_user_id != None,
                    FeedbackItem.last_sender_user_id != user.id,
                    or_(
                        FeedbackItem.recipient_last_read_at == None,
                        FeedbackItem.recipient_last_read_at < feedback_last_message_at,
                    ),
                ),
            )
        ).order_by(FeedbackItem.last_message_at.desc(), FeedbackItem.created_at.desc()).limit(20)
    )
    notifications.extend(
        _serialize_feedback_notification(item, user.id)
        for item in feedback_result.scalars().all()
    )

    system_notice_result = await db.execute(
        select(SystemNotice).where(
            SystemNotice.recipient_user_id == user.id,
            SystemNotice.status == "active",
            or_(SystemNotice.expires_at == None, SystemNotice.expires_at > now),
        ).order_by(SystemNotice.created_at.desc())
    )
    for item in system_notice_result.scalars().all():
        notice_type = item.level if item.level in {"info", "warning", "error"} else "info"
        notifications.append({
            "id": item.id,
            "source": "system_notice",
            "type": notice_type,
            "category": "alert" if notice_type in {"warning", "error"} else "notice",
            "title": item.title,
            "message": item.content,
            "action_path": item.action_path,
            "created_at": item.created_at.isoformat() if item.created_at else now.isoformat(),
        })

    return notifications
