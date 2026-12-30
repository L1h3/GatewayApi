import logging
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.rate_limiter import get_redis
from app.core.runtime_config import get_runtime_int_config
from app.models.api_key import ApiKey
from app.models.task import AsyncTask
from app.models.user import User

MEDIA_TASK_TYPES = ("video", "image")
ACTIVE_MEDIA_STATUSES = ("pending", "running")
_SUBMIT_CONCURRENCY_PREFIX = "media:submit:"
_SUBMIT_CONCURRENCY_TTL_SECONDS = 120

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MediaSubmitSlot:
    channel_key: str | None = None
    binding_key: str | None = None


def _positive_limit(value: object) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _submit_binding_identity(channel_model: object) -> str:
    for attr in ("channel_model_id", "id", "upstream_model", "model_name"):
        value = getattr(channel_model, attr, None)
        if value:
            return str(value)
    return "unknown"


def _submit_channel_key(channel: object) -> str:
    channel_id = str(getattr(channel, "id", "") or "unknown")
    return f"{_SUBMIT_CONCURRENCY_PREFIX}channel:{channel_id}"


def _submit_binding_key(channel: object, channel_model: object) -> str:
    channel_id = str(getattr(channel, "id", "") or "unknown")
    binding_id = _submit_binding_identity(channel_model)
    return f"{_SUBMIT_CONCURRENCY_PREFIX}binding:{channel_id}:{binding_id}"


async def _redis_incr_submit_key(key: str) -> int:
    try:
        redis = await get_redis()
        current = await redis.incr(key)
        await redis.expire(key, _SUBMIT_CONCURRENCY_TTL_SECONDS)
        return int(current or 0)
    except (ConnectionError, OSError, TimeoutError) as exc:
        logger.warning("Redis media submit concurrency incr failed for %s: %s", key, exc)
        return 0
    except Exception as exc:
        logger.error("Unexpected media submit concurrency incr error for %s: %s", key, exc)
        return 0


async def _redis_decr_submit_key(key: str):
    try:
        redis = await get_redis()
        current = await redis.decr(key)
        if int(current or 0) < 0:
            await redis.set(key, 0, ex=_SUBMIT_CONCURRENCY_TTL_SECONDS)
    except (ConnectionError, OSError, TimeoutError) as exc:
        logger.warning("Redis media submit concurrency decr failed for %s: %s", key, exc)
    except Exception as exc:
        logger.error("Unexpected media submit concurrency decr error for %s: %s", key, exc)


async def acquire_media_submit_slot(
    channel: object,
    channel_model: object,
    *,
    db: AsyncSession | None = None,
) -> tuple[bool, MediaSubmitSlot | None, str | None]:
    """Acquire short-lived media submit concurrency slots.

    These slots protect the upstream task-creation HTTP call only. They are
    released after submit success/failure and do not count the long media
    generation period that is tracked by AsyncTask status.
    """
    settings = get_settings()
    binding_limit = _positive_limit(await get_runtime_int_config(
        "media_submit_concurrency_limit_binding",
        int(settings.MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING or 0),
        db=db,
        min_value=0,
    ))
    channel_limit = _positive_limit(await get_runtime_int_config(
        "media_submit_concurrency_limit_channel",
        int(settings.MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL or 0),
        db=db,
        min_value=0,
    ))

    channel_key = _submit_channel_key(channel) if channel_limit else None
    binding_key = _submit_binding_key(channel, channel_model) if binding_limit else None

    if channel_key:
        current_channel = await _redis_incr_submit_key(channel_key)
        if current_channel and current_channel > channel_limit:
            await _redis_decr_submit_key(channel_key)
            return (
                False,
                None,
                f"当前渠道提交中任务已达上限（{channel_limit}/{channel_limit}），请稍后再提交",
            )

    if binding_key:
        current_binding = await _redis_incr_submit_key(binding_key)
        if current_binding and current_binding > binding_limit:
            await _redis_decr_submit_key(binding_key)
            if channel_key:
                await _redis_decr_submit_key(channel_key)
            return (
                False,
                None,
                f"当前渠道模型提交中任务已达上限（{binding_limit}/{binding_limit}），请稍后再提交",
            )

    if not channel_key and not binding_key:
        return True, None, None
    return True, MediaSubmitSlot(channel_key=channel_key, binding_key=binding_key), None


async def release_media_submit_slot(slot: MediaSubmitSlot | None):
    if slot is None:
        return
    if slot.binding_key:
        await _redis_decr_submit_key(slot.binding_key)
    if slot.channel_key:
        await _redis_decr_submit_key(slot.channel_key)


async def _account_limit(api_key: ApiKey, db: AsyncSession) -> int:
    settings = get_settings()
    role = str(getattr(getattr(api_key, "user", None), "role", "") or "user").lower()
    if role == "super_admin":
        return _positive_limit(await get_runtime_int_config(
            "media_running_task_limit_super_admin",
            int(settings.MEDIA_RUNNING_TASK_LIMIT_SUPER_ADMIN or 0),
            db=db,
            min_value=0,
        ))
    if role == "org_admin":
        return _positive_limit(await get_runtime_int_config(
            "media_running_task_limit_org_admin",
            int(settings.MEDIA_RUNNING_TASK_LIMIT_ORG_ADMIN or 0),
            db=db,
            min_value=0,
        ))
    return _positive_limit(await get_runtime_int_config(
        "media_running_task_limit_user",
        int(settings.MEDIA_RUNNING_TASK_LIMIT_USER or 0),
        db=db,
        min_value=0,
    ))


async def _count_running_media_tasks(
    db: AsyncSession,
    *,
    user_id: str | None = None,
    org_id: str | None = None,
) -> int:
    query = select(func.count(AsyncTask.id)).where(
        AsyncTask.task_type.in_(MEDIA_TASK_TYPES),
        AsyncTask.status.in_(ACTIVE_MEDIA_STATUSES),
    )
    if user_id:
        query = query.where(AsyncTask.user_id == user_id)
    if org_id:
        query = query.join(User, AsyncTask.user_id == User.id).where(User.org_id == org_id)
    result = await db.execute(query)
    return int(result.scalar_one() or 0)


async def check_media_task_capacity(db: AsyncSession, api_key: ApiKey) -> tuple[bool, str | None]:
    """Check long-running media task capacity before submitting upstream.

    Per-account limits are intentionally account scoped even for org admins and
    super admins. Organization and platform limits are aggregate safety valves.
    """
    settings = get_settings()
    user_id = getattr(api_key, "user_id", None)
    org_id = getattr(api_key, "org_id", None) or getattr(getattr(api_key, "user", None), "org_id", None)

    account_limit = await _account_limit(api_key, db)
    if account_limit and user_id:
        account_running = await _count_running_media_tasks(db, user_id=user_id)
        if account_running >= account_limit:
            return False, f"当前账号运行中的媒体任务已达上限（{account_running}/{account_limit}），请等待任务完成后再提交"

    org_limit = _positive_limit(await get_runtime_int_config(
        "media_running_task_limit_org",
        int(settings.MEDIA_RUNNING_TASK_LIMIT_ORG or 0),
        db=db,
        min_value=0,
    ))
    if org_limit and org_id:
        org_running = await _count_running_media_tasks(db, org_id=org_id)
        if org_running >= org_limit:
            return False, f"当前组织运行中的媒体任务已达上限（{org_running}/{org_limit}），请等待任务完成后再提交"

    platform_limit = _positive_limit(await get_runtime_int_config(
        "media_running_task_limit_platform",
        int(settings.MEDIA_RUNNING_TASK_LIMIT_PLATFORM or 0),
        db=db,
        min_value=0,
    ))
    if platform_limit:
        platform_running = await _count_running_media_tasks(db)
        if platform_running >= platform_limit:
            return False, f"平台运行中的媒体任务已达上限（{platform_running}/{platform_limit}），请稍后再提交"

    return True, None
