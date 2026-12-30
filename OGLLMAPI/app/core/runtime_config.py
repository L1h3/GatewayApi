import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.cache import config_cache
from app.models.config import SystemConfig

logger = logging.getLogger(__name__)


def _settings_default(env_name: str, fallback: object) -> str:
    value = getattr(get_settings(), env_name, fallback)
    return str(value)


MEDIA_RUNTIME_CONFIG_DEFAULTS = {
    "media_running_task_limit_user": {
        "value": _settings_default("MEDIA_RUNNING_TASK_LIMIT_USER", 3),
        "description": "普通账号运行中的图片/视频异步任务上限，0 表示不限制",
    },
    "media_running_task_limit_org_admin": {
        "value": _settings_default("MEDIA_RUNNING_TASK_LIMIT_ORG_ADMIN", 3),
        "description": "组织管理员账号运行中的图片/视频异步任务上限，0 表示不限制",
    },
    "media_running_task_limit_super_admin": {
        "value": _settings_default("MEDIA_RUNNING_TASK_LIMIT_SUPER_ADMIN", 3),
        "description": "平台管理员账号运行中的图片/视频异步任务上限，0 表示不限制",
    },
    "media_running_task_limit_org": {
        "value": _settings_default("MEDIA_RUNNING_TASK_LIMIT_ORG", 20),
        "description": "单个组织运行中的图片/视频异步任务总上限，0 表示不限制",
    },
    "media_running_task_limit_platform": {
        "value": _settings_default("MEDIA_RUNNING_TASK_LIMIT_PLATFORM", 100),
        "description": "全平台运行中的图片/视频异步任务总上限，0 表示不限制",
    },
    "media_submit_concurrency_limit_binding": {
        "value": _settings_default("MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING", 3),
        "description": "单个渠道模型绑定同时提交上游的任务数，0 表示不限制",
    },
    "media_submit_concurrency_limit_channel": {
        "value": _settings_default("MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL", 15),
        "description": "单个渠道同时提交上游的任务数，0 表示不限制",
    },
    "media_submit_http_timeout_seconds": {
        "value": _settings_default("MEDIA_SUBMIT_HTTP_TIMEOUT_SECONDS", 30),
        "description": "提交上游任务的单次 HTTP 请求超时秒数，不代表生成总等待时间",
    },
    "media_query_http_timeout_seconds": {
        "value": _settings_default("MEDIA_QUERY_HTTP_TIMEOUT_SECONDS", 30),
        "description": "查询上游任务的单次 HTTP 请求超时秒数，不代表生成总等待时间",
    },
    "media_task_total_timeout_minutes": {
        "value": _settings_default("MEDIA_TASK_TOTAL_TIMEOUT_MINUTES", 10),
        "description": "媒体任务从上游受理后最长等待分钟数，超过后最终查询一次并收口",
    },
    "media_poll_task_timeout_seconds": {
        "value": _settings_default("MEDIA_POLL_TASK_TIMEOUT_SECONDS", 30),
        "description": "worker 单个任务轮询处理的超时秒数，防止单个慢查询阻塞整轮处理",
    },
    "media_poll_batch_size": {
        "value": _settings_default("MEDIA_POLL_BATCH_SIZE", 10),
        "description": "worker 每轮处理的媒体任务数量",
    },
}

_MEDIA_RUNTIME_ENV_NAMES = {
    "media_running_task_limit_user": "MEDIA_RUNNING_TASK_LIMIT_USER",
    "media_running_task_limit_org_admin": "MEDIA_RUNNING_TASK_LIMIT_ORG_ADMIN",
    "media_running_task_limit_super_admin": "MEDIA_RUNNING_TASK_LIMIT_SUPER_ADMIN",
    "media_running_task_limit_org": "MEDIA_RUNNING_TASK_LIMIT_ORG",
    "media_running_task_limit_platform": "MEDIA_RUNNING_TASK_LIMIT_PLATFORM",
    "media_submit_concurrency_limit_binding": "MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING",
    "media_submit_concurrency_limit_channel": "MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL",
    "media_submit_http_timeout_seconds": "MEDIA_SUBMIT_HTTP_TIMEOUT_SECONDS",
    "media_query_http_timeout_seconds": "MEDIA_QUERY_HTTP_TIMEOUT_SECONDS",
    "media_task_total_timeout_minutes": "MEDIA_TASK_TOTAL_TIMEOUT_MINUTES",
    "media_poll_task_timeout_seconds": "MEDIA_POLL_TASK_TIMEOUT_SECONDS",
    "media_poll_batch_size": "MEDIA_POLL_BATCH_SIZE",
}


def default_runtime_config_value(key: str, fallback: object = 0) -> object:
    env_name = _MEDIA_RUNTIME_ENV_NAMES.get(key)
    if env_name:
        return getattr(get_settings(), env_name, fallback)
    return fallback


async def get_runtime_config_value(
    key: str,
    default: object,
    *,
    db: AsyncSession | None = None,
) -> object:
    cached = config_cache.get(key)
    if cached is not None:
        return cached

    if db is not None:
        try:
            value = await db.scalar(select(SystemConfig.value).where(SystemConfig.key == key))
            if value not in (None, ""):
                config_cache.set(key, value)
                return value
        except Exception as exc:
            logger.warning("Failed to read runtime config %s from database: %s", key, exc)

    return default


async def get_runtime_int_config(
    key: str,
    default: int,
    *,
    db: AsyncSession | None = None,
    min_value: int = 0,
) -> int:
    raw = await get_runtime_config_value(key, default, db=db)
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return default
    return value if value >= min_value else default


async def get_runtime_float_config(
    key: str,
    default: float,
    *,
    db: AsyncSession | None = None,
    min_value: float = 0.0,
) -> float:
    raw = await get_runtime_config_value(key, default, db=db)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return value if value >= min_value else default
