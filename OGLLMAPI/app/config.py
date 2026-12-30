import secrets
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings
from functools import lru_cache

# 项目统一时区
TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")


def now_shanghai() -> datetime:
    """返回当前上海时间（无时区标记，兼容 TIMESTAMP WITHOUT TIME ZONE 列）"""
    return datetime.now(tz=TZ_SHANGHAI).replace(tzinfo=None)


def serialize_shanghai_datetime(dt: datetime | None) -> str | None:
    """序列化项目内无时区上海时间，并显式带上 +08:00 偏移。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ_SHANGHAI).isoformat()
    return dt.astimezone(TZ_SHANGHAI).isoformat()


class Settings(BaseSettings):
    # Environment
    ENVIRONMENT: str = "development"  # development / production
    LOG_FORMAT: str = "text"  # text / json
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = ""
    LOG_FILE_MAX_BYTES: int = 100 * 1024 * 1024
    LOG_FILE_BACKUP_COUNT: int = 10
    ERROR_LOG_FILE: str = ""
    ERROR_LOG_FILE_MAX_BYTES: int = 100 * 1024 * 1024
    ERROR_LOG_FILE_BACKUP_COUNT: int = 10

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/ogllmapi"
    DB_POOL_SIZE: int = 3
    DB_MAX_OVERFLOW: int = 2
    DB_POOL_TIMEOUT: int = 10
    DB_POOL_RECYCLE_SECONDS: int = 900
    DB_CONNECT_TIMEOUT_SECONDS: float = 10.0
    DB_MIGRATION_LOCK_TIMEOUT_SECONDS: float = 15.0
    DB_MIGRATION_ADVISORY_LOCK_WAIT_SECONDS: float = 120.0
    DB_MIGRATION_ADVISORY_LOCK_RETRY_SECONDS: float = 2.0
    DB_MIGRATION_STATEMENT_TIMEOUT_SECONDS: float = 120.0
    DB_MIGRATION_IDLE_TX_TIMEOUT_SECONDS: float = 60.0
    RUN_STARTUP_MIGRATIONS: bool = False
    RUN_METADATA_CREATE_ALL: bool = True

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT
    JWT_SECRET_KEY: str = "your-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30  # 缩短为 30 分钟

    # Admin
    ADMIN_USERNAME: str = "admin"
    ADMIN_EMAIL: str = "admin@local.invalid"
    ADMIN_PASSWORD: str = "admin123456"

    # Server
    SERVER_HOST: str = "0.0.0.0"
    SERVER_PORT: int = 8000
    PUBLIC_BASE_URL: str = ""
    ENABLE_SCHEDULER: bool = True
    READYZ_DB_TIMEOUT_SECONDS: float = 2.0
    READYZ_REDIS_TIMEOUT_SECONDS: float = 1.0
    PLATFORM_MEDIA_CACHE_ENABLED: bool = False
    MEDIA_TASK_TOTAL_TIMEOUT_MINUTES: int = 10
    MEDIA_POLL_TASK_TIMEOUT_SECONDS: int = 30
    MEDIA_POLL_BATCH_SIZE: int = 10
    MEDIA_SUBMIT_HTTP_TIMEOUT_SECONDS: float = 30.0
    MEDIA_QUERY_HTTP_TIMEOUT_SECONDS: float = 30.0
    MEDIA_RUNNING_TASK_LIMIT_USER: int = 3
    MEDIA_RUNNING_TASK_LIMIT_ORG_ADMIN: int = 3
    MEDIA_RUNNING_TASK_LIMIT_SUPER_ADMIN: int = 3
    MEDIA_RUNNING_TASK_LIMIT_ORG: int = 20
    MEDIA_RUNNING_TASK_LIMIT_PLATFORM: int = 100
    MEDIA_SUBMIT_CONCURRENCY_LIMIT_BINDING: int = 3
    MEDIA_SUBMIT_CONCURRENCY_LIMIT_CHANNEL: int = 15
    VIDEO_STORAGE_BACKEND: str = "minio"
    REQUIRE_VIDEO_STORAGE: bool = False
    ENABLE_REALTIME_API: bool = False
    VIDEO_STORAGE_DIR: str = "/app/storage/videos"
    PLAYGROUND_MEDIA_DIR: str = "storage/playground-media"

    # MinIO / S3-compatible object storage
    MINIO_ENDPOINT: str = ""
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = "ogllmapi-videos"
    MINIO_SECURE: bool = False

    # Rate Limiting
    GLOBAL_RATE_LIMIT: int = 1000
    DEFAULT_KEY_RATE_LIMIT: int = 20
    MEDIA_GENERATION_LIMIT_PER_MINUTE: int = 3

    # Trusted Proxies (逗号分隔，仅这些 IP 的 X-Forwarded-For 被信任)
    TRUSTED_PROXIES: str = "127.0.0.1,172.17.0.1"

    # CORS (逗号分隔，* 表示全部)
    CORS_ORIGINS: str = "*"

    # Registration email verification
    SMTP_HOST: str = ""
    SMTP_PORT: int = 465
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_SSL: bool = True
    REGISTER_CODE_EXPIRE_SECONDS: int = 600
    REGISTER_CODE_COOLDOWN_SECONDS: int = 60
    REGISTER_SEND_LIMIT_PER_EMAIL_HOUR: int = 5
    REGISTER_SEND_LIMIT_PER_IP_HOUR: int = 20
    REGISTER_ATTEMPT_LIMIT_PER_EMAIL_HOUR: int = 10
    REGISTER_ATTEMPT_LIMIT_PER_IP_HOUR: int = 30

    # Pricing
    PRICING_MULTIPLIER: float = 1.3

    # Model market auto recovery
    MODEL_AUTO_RECOVERY_ENABLED: bool = True
    MODEL_AUTO_RECOVERY_INTERVAL_SECONDS: int = 180
    MODEL_AUTO_RECOVERY_BATCH_SIZE: int = 20
    MODEL_AUTO_RECOVERY_CONCURRENCY: int = 3
    MODEL_AUTO_RECOVERY_EXACT_MEDIA_PROBE: bool = False

    # WeChat Pay
    WECHAT_APP_ID: str = ""
    WECHAT_MCH_ID: str = ""
    WECHAT_API_KEY_V3: str = ""
    WECHAT_SERIAL_NO: str = ""
    WECHAT_PRIVATE_KEY_PATH: str = ""
    WECHAT_NOTIFY_URL: str = ""
    # Alipay
    ALIPAY_APP_ID: str = ""
    ALIPAY_PRIVATE_KEY_PATH: str = ""
    ALIPAY_PUBLIC_KEY_PATH: str = ""
    ALIPAY_NOTIFY_URL: str = ""
    ALIPAY_REFUND_NOTIFY_URL: str = ""
    ALIPAY_RETURN_URL: str = ""  # 电脑网站支付完成后同步跳转地址
    ALIPAY_APP_CERT_PATH: str = ""
    ALIPAY_ALIPAY_CERT_PATH: str = ""
    ALIPAY_ROOT_CERT_PATH: str = ""
    ALIPAY_SANDBOX: bool = False

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


_INSECURE_DEFAULTS = {
    "JWT_SECRET_KEY": "your-secret-key-change-in-production",
    "ADMIN_PASSWORD": "admin123456",
}


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    log = logging.getLogger(__name__)

    is_prod = s.ENVIRONMENT.lower() == "production"

    # JWT 密钥检查
    if s.JWT_SECRET_KEY == _INSECURE_DEFAULTS["JWT_SECRET_KEY"]:
        if is_prod:
            raise RuntimeError(
                "生产环境禁止使用默认 JWT_SECRET_KEY，请在 .env 中设置安全密钥"
            )
        s.JWT_SECRET_KEY = secrets.token_urlsafe(48)
        log.warning(
            "JWT_SECRET_KEY 使用默认值，已自动生成随机密钥。"
            "重启后所有 token 失效，请在 .env 中设置固定值。"
        )

    # 管理员密码检查
    if s.ADMIN_PASSWORD == _INSECURE_DEFAULTS["ADMIN_PASSWORD"] and is_prod:
        raise RuntimeError(
            "生产环境禁止使用默认管理员密码，请在 .env 中设置 ADMIN_PASSWORD"
        )

    # CORS 通配符检查
    if "*" in s.CORS_ORIGINS and is_prod:
        raise RuntimeError(
            "生产环境禁止使用 CORS_ORIGINS=*，请在 .env 中配置具体域名"
        )

    return s
