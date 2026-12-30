import secrets
import logging

from fastapi import HTTPException

from app.config import get_settings
from app.core.mailer import send_email
from app.core.rate_limiter import check_rate_limit, get_redis


_REGISTER_CODE_PREFIX = "register:code:"
_REGISTER_COOLDOWN_PREFIX = "register:cooldown:"
_PASSWORD_RESET_CODE_PREFIX = "password_reset:code:"
_PASSWORD_RESET_COOLDOWN_PREFIX = "password_reset:cooldown:"
logger = logging.getLogger(__name__)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _code_key(email: str, purpose: str) -> str:
    prefix = _PASSWORD_RESET_CODE_PREFIX if purpose == "password_reset" else _REGISTER_CODE_PREFIX
    return f"{prefix}{normalize_email(email)}"


def _cooldown_key(email: str, purpose: str) -> str:
    prefix = _PASSWORD_RESET_COOLDOWN_PREFIX if purpose == "password_reset" else _REGISTER_COOLDOWN_PREFIX
    return f"{prefix}{normalize_email(email)}"


def _build_register_email(code: str, expire_seconds: int) -> tuple[str, str]:
    minutes = max(1, expire_seconds // 60)
    subject = "OG AI Center 注册验证码"
    body = (
        "您好，\n\n"
        f"您的注册验证码是：{code}\n"
        f"验证码 {minutes} 分钟内有效，仅可用于 OG AI Center 注册。\n\n"
        "如果这不是您的操作，请忽略本邮件。"
    )
    return subject, body


def _build_password_reset_email(code: str, expire_seconds: int) -> tuple[str, str]:
    minutes = max(1, expire_seconds // 60)
    subject = "OG AI Center 密码重置验证码"
    body = (
        "您好，\n\n"
        f"您的密码重置验证码是：{code}\n"
        f"验证码 {minutes} 分钟内有效，仅可用于重置 OG AI Center 登录密码。\n\n"
        "如果这不是您的操作，请立即忽略本邮件，并联系管理员检查账号安全。"
    )
    return subject, body


def _rate_limit_prefix(purpose: str) -> str:
    return "password_reset" if purpose == "password_reset" else "register"


def _rate_limit_message(purpose: str, target: str) -> str:
    subject = "该邮箱" if target == "email" else "当前 IP "
    if purpose == "password_reset":
        return f"{subject}密码重置请求过于频繁，请稍后重试"
    return f"{subject}发送过于频繁，请稍后重试"


async def _send_email_code(email: str, client_ip: str, *, purpose: str, limits_checked: bool = False) -> int:
    settings = get_settings()
    email = normalize_email(email)
    redis = await get_redis()
    cooldown_seconds = settings.REGISTER_CODE_COOLDOWN_SECONDS

    if not limits_checked:
        cooldown_ttl = await redis.ttl(_cooldown_key(email, purpose))
        if cooldown_ttl > 0:
            raise HTTPException(status_code=429, detail=f"验证码已发送，请 {cooldown_ttl} 秒后重试")

        rate_prefix = _rate_limit_prefix(purpose)
        allowed = await check_rate_limit(
            f"{rate_prefix}_send_email:{email}",
            settings.REGISTER_SEND_LIMIT_PER_EMAIL_HOUR,
            window=3600,
        )
        if not allowed:
            raise HTTPException(status_code=429, detail=_rate_limit_message(purpose, "email"))

        allowed = await check_rate_limit(
            f"{rate_prefix}_send_ip:{client_ip or 'unknown'}",
            settings.REGISTER_SEND_LIMIT_PER_IP_HOUR,
            window=3600,
        )
        if not allowed:
            raise HTTPException(status_code=429, detail=_rate_limit_message(purpose, "ip"))

    code = f"{secrets.randbelow(1_000_000):06d}"
    expire_seconds = settings.REGISTER_CODE_EXPIRE_SECONDS

    await redis.set(_code_key(email, purpose), code, ex=expire_seconds)
    await redis.set(_cooldown_key(email, purpose), "1", ex=cooldown_seconds)
    subject, body = (
        _build_password_reset_email(code, expire_seconds)
        if purpose == "password_reset"
        else _build_register_email(code, expire_seconds)
    )
    try:
        await send_email(email, subject, body)
    except RuntimeError as exc:
        await redis.delete(_code_key(email, purpose), _cooldown_key(email, purpose))
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to send %s verification email to %s", purpose, email)
        await redis.delete(_code_key(email, purpose), _cooldown_key(email, purpose))
        raise HTTPException(status_code=503, detail="验证码发送失败，请稍后重试") from exc
    return cooldown_seconds


async def _prepare_code_request(
    email: str,
    client_ip: str,
    *,
    purpose: str,
    check_cooldown: bool = True,
    reserve_cooldown: bool = True,
) -> int:
    """对发码请求做统一限流，并按需预留冷却窗口。"""
    settings = get_settings()
    email = normalize_email(email)
    redis = await get_redis()
    cooldown_seconds = settings.REGISTER_CODE_COOLDOWN_SECONDS

    if check_cooldown:
        cooldown_ttl = await redis.ttl(_cooldown_key(email, purpose))
        if cooldown_ttl > 0:
            raise HTTPException(status_code=429, detail=f"验证码已发送，请 {cooldown_ttl} 秒后重试")

    rate_prefix = _rate_limit_prefix(purpose)
    allowed = await check_rate_limit(
        f"{rate_prefix}_send_email:{email}",
        settings.REGISTER_SEND_LIMIT_PER_EMAIL_HOUR,
        window=3600,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=_rate_limit_message(purpose, "email"))

    allowed = await check_rate_limit(
        f"{rate_prefix}_send_ip:{client_ip or 'unknown'}",
        settings.REGISTER_SEND_LIMIT_PER_IP_HOUR,
        window=3600,
    )
    if not allowed:
        raise HTTPException(status_code=429, detail=_rate_limit_message(purpose, "ip"))

    if reserve_cooldown:
        await redis.set(_cooldown_key(email, purpose), "1", ex=cooldown_seconds)
    return cooldown_seconds


async def _verify_email_code(email: str, code: str, *, purpose: str) -> None:
    email = normalize_email(email)
    redis = await get_redis()
    expected = await redis.get(_code_key(email, purpose))
    if not expected:
        raise HTTPException(status_code=400, detail="验证码不存在或已过期")
    if expected != code:
        raise HTTPException(status_code=400, detail="验证码错误")
    await redis.delete(_code_key(email, purpose), _cooldown_key(email, purpose))


async def send_register_code(email: str, client_ip: str, *, limits_checked: bool = False) -> int:
    return await _send_email_code(email, client_ip, purpose="register", limits_checked=limits_checked)


async def prepare_register_code_request(
    email: str,
    client_ip: str,
    *,
    check_cooldown: bool = True,
    reserve_cooldown: bool = True,
) -> int:
    return await _prepare_code_request(
        email,
        client_ip,
        purpose="register",
        check_cooldown=check_cooldown,
        reserve_cooldown=reserve_cooldown,
    )


async def verify_register_code(email: str, code: str) -> None:
    await _verify_email_code(email, code, purpose="register")


async def send_password_reset_code(email: str, client_ip: str, *, limits_checked: bool = False) -> int:
    return await _send_email_code(email, client_ip, purpose="password_reset", limits_checked=limits_checked)


async def prepare_password_reset_code_request(
    email: str,
    client_ip: str,
    *,
    check_cooldown: bool = True,
    reserve_cooldown: bool = True,
) -> int:
    return await _prepare_code_request(
        email,
        client_ip,
        purpose="password_reset",
        check_cooldown=check_cooldown,
        reserve_cooldown=reserve_cooldown,
    )


async def verify_password_reset_code(email: str, code: str) -> None:
    await _verify_email_code(email, code, purpose="password_reset")
