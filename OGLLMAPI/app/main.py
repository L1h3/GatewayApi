import os
import uuid
import logging
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response, FileResponse, JSONResponse
from sqlalchemy import bindparam, select, func, text

from app.config import get_settings
from app.database import init_db, async_session
from app.middleware.request_logging import RequestLoggingMiddleware

from app.api.auth import router as auth_router
from app.api.v1.chat import router as chat_router
from app.api.v1.models import router as models_router
from app.api.v1.embeddings import router as embeddings_router
from app.api.v1.images import router as images_router
from app.api.v1.audio import router as audio_router
from app.api.v1.completions import router as completions_router
from app.api.v1.moderations import router as moderations_router
from app.api.v1.files import router as files_router
from app.api.v1.batches import router as batches_router
from app.api.v1.assistants import router as assistants_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.responses import router as responses_router
from app.api.v1.messages import router as messages_router
from app.api.v1.rerank import router as rerank_router
from app.api.v1.gemini import router as gemini_router
from app.api.v1.websocket_relay import router as ws_router
from app.api.admin.channels import router as channels_router
from app.api.admin.organizations import router as orgs_router
from app.api.admin.model_policy import router as model_policy_router
from app.api.admin.users import router as users_router
from app.api.admin.billing import router as billing_router
from app.api.admin.settings import router as settings_router
from app.api.admin.tasks import router as admin_tasks_router
from app.api.admin.model_presets import router as model_presets_router
from app.api.admin.published_models import router as published_models_router
from app.api.admin.payments import router as admin_payments_router
from app.api.admin.account_ledger import router as admin_account_ledger_router
from app.api.admin.recharge_records import router as admin_recharge_records_router
from app.api.admin.subscriptions import router as subscriptions_router
from app.api.admin.distribution import router as distribution_router
from app.api.admin.invitations import router as admin_invitations_router
from app.api.payment import router as payment_router
from app.api.invitations import router as invitations_router
from app.api.feedback import router as feedback_router
from app.api.system_notice import router as system_notice_router
from app.api.playground import router as playground_router
import app.models.config  # noqa: F401
import app.models.subscription  # noqa: F401 — 确保订阅表被创建
import app.models.published_model  # noqa: F401 — PublishedModel & ModelProvider 表
import app.models.task  # noqa: F401 — 确保任务表被创建
import app.models.channel_cost  # noqa: F401
import app.models.balance_adjustment  # noqa: F401
import app.models.reconciliation_issue  # noqa: F401
import app.models.task_error_log  # noqa: F401
import app.models.alerting  # noqa: F401
import app.models.feedback  # noqa: F401
import app.models.feedback_message  # noqa: F401
import app.models.system_notice  # noqa: F401
import app.models.distribution  # noqa: F401
import app.models.invitation  # noqa: F401
import app.models.playground  # noqa: F401
from app.core.scheduler import start_scheduler, stop_scheduler
from app.core.logging import configure_logging
from app.core.request_id import get_request_id
from app.core.json_safety import finite_float, json_safe_value

configure_logging()

settings = get_settings()


class SafeJSONResponse(JSONResponse):
    """Ensure dirty numeric values cannot make JSON rendering return HTTP 500."""

    def render(self, content) -> bytes:
        return super().render(json_safe_value(jsonable_encoder(content)))


app = FastAPI(
    title="OG AI Center",
    description="企业级 AI API 聚合网关，支持 OpenAI/Anthropic/Gemini 三协议、多渠道路由、自动容灾与计费",
    version="2.0.0",
    default_response_class=SafeJSONResponse,
)

# ── 全局异常处理：统一为 OpenAI 标准错误格式 ──
from fastapi.exceptions import RequestValidationError
from app.core.errors import APIError


def _is_anthropic_client_path(request) -> bool:
    """Anthropic SDK 期望 ``{"type": "error", "error": {...}}`` 错误结构。"""
    path = getattr(getattr(request, "url", None), "path", "") or ""
    return path.rstrip("/") in {"/v1/messages", "/v1/messages/count_tokens"}


def _anthropic_error_response(status_code: int, message) -> JSONResponse:
    error_type = {
        400: "invalid_request_error",
        401: "authentication_error",
        403: "permission_error",
        404: "not_found_error",
        413: "request_too_large",
        429: "rate_limit_error",
        529: "overloaded_error",
    }.get(status_code, "api_error" if status_code >= 500 else "invalid_request_error")
    return JSONResponse(
        status_code=status_code,
        content={"type": "error", "error": {"type": error_type, "message": message}},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """HTTPException → OpenAI 标准错误格式"""
    request_id = get_request_id(request)
    log = logging.getLogger("ogllmapi.errors")
    if exc.status_code >= 500:
        log.error("http_exception status_code=%s detail=%s", exc.status_code, exc.detail)
    elif exc.status_code >= 400:
        log.info("http_exception status_code=%s detail=%s", exc.status_code, exc.detail)
    if _is_anthropic_client_path(request):
        response = _anthropic_error_response(exc.status_code, exc.detail)
        response.headers["X-Request-Id"] = request_id
        return response
    return JSONResponse(
        status_code=exc.status_code,
        headers={"X-Request-Id": request_id},
        content={
            "error": {
                "message": exc.detail,
                "type": "invalid_request_error" if exc.status_code < 500 else "server_error",
                "code": str(exc.status_code),
                "request_id": request_id,
            }
        },
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    """请求参数校验错误 → OpenAI 格式"""
    request_id = get_request_id(request)
    logging.getLogger("ogllmapi.errors").info(
        "request_validation_error detail=%s",
        exc.errors()[:3] if exc.errors() else "Invalid request",
    )
    message = str(exc.errors()[0]["msg"]) if exc.errors() else "Invalid request"
    if _is_anthropic_client_path(request):
        response = _anthropic_error_response(400, message)
        response.headers["X-Request-Id"] = request_id
        return response
    return JSONResponse(
        status_code=400,
        headers={"X-Request-Id": request_id},
        content={
            "error": {
                "message": message,
                "type": "invalid_request_error",
                "code": "invalid_request",
                "request_id": request_id,
            }
        },
    )

@app.exception_handler(APIError)
async def api_error_handler(request, exc):
    """自定义 APIError → OpenAI 格式"""
    request_id = get_request_id(request)
    log = logging.getLogger("ogllmapi.errors")
    if exc.http_status >= 500:
        log.error("api_error status_code=%s code=%s message=%s", exc.http_status, exc.code, exc.message)
    else:
        log.info("api_error status_code=%s code=%s message=%s", exc.http_status, exc.code, exc.message)
    if _is_anthropic_client_path(request):
        response = _anthropic_error_response(exc.http_status, exc.message)
        response.headers["X-Request-Id"] = request_id
        return response
    content = exc.to_dict()
    content["error"]["request_id"] = request_id
    return JSONResponse(status_code=exc.http_status, headers={"X-Request-Id": request_id}, content=content)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    """未预期异常统一返回友好 JSON，避免前端拿到纯文本 500。"""
    request_id = get_request_id(request)
    logging.getLogger("ogllmapi.errors").exception("unhandled_exception: %s", exc)
    if _is_anthropic_client_path(request):
        response = _anthropic_error_response(500, "服务暂时异常，请稍后重试")
        response.headers["X-Request-Id"] = request_id
        return response
    return JSONResponse(
        status_code=500,
        headers={"X-Request-Id": request_id},
        content={
            "error": {
                "message": "服务暂时异常，请稍后重试",
                "type": "server_error",
                "code": "500",
                "request_id": request_id,
            }
        },
    )


# Middleware
_cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True if "*" not in _cors_origins else False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestLoggingMiddleware)


# ── 维护模式中间件：对 /v1 请求返回 503 ──
from starlette.middleware.base import BaseHTTPMiddleware

class MaintenanceModeMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.url.path.startswith("/v1"):
            from app.core.billing import is_maintenance_mode
            if await is_maintenance_mode():
                return JSONResponse(
                    status_code=503,
                    headers={"X-Service-Status": "maintenance"},
                    content={
                        "error": {
                            "message": "系统维护中，请稍后重试",
                            "type": "server_error",
                            "code": "MAINTENANCE_MODE",
                        }
                    },
                )
        return await call_next(request)

app.add_middleware(MaintenanceModeMiddleware)

# Routes - OpenAI 兼容接口
app.include_router(chat_router, prefix="/v1")
app.include_router(models_router, prefix="/v1")
app.include_router(embeddings_router, prefix="/v1")
app.include_router(images_router, prefix="/v1")
app.include_router(audio_router, prefix="/v1")
app.include_router(completions_router, prefix="/v1")
app.include_router(moderations_router, prefix="/v1")
app.include_router(files_router, prefix="/v1")
app.include_router(batches_router, prefix="/v1")
app.include_router(assistants_router, prefix="/v1")
app.include_router(tasks_router, prefix="/v1")
app.include_router(responses_router, prefix="/v1")
app.include_router(messages_router, prefix="/v1")
app.include_router(rerank_router, prefix="/v1")
app.include_router(gemini_router, prefix="/v1beta")  # Gemini 原生格式: /v1beta/models/{model}:generateContent
if settings.ENABLE_REALTIME_API:
    app.include_router(ws_router)  # WebSocket 路由自带 /v1/realtime 前缀


# ── 公开定价接口 /api/pricing（无需认证，兼容 new-api 格式）──

async def _table_columns(db, table_name: str) -> set[str]:
    result = await db.execute(
        text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = :table_name
            """
        ),
        {"table_name": table_name},
    )
    return {row[0] for row in result.all()}


def _column_expr(columns: set[str], alias: str, column: str, fallback: str) -> str:
    return f"{alias}.{column} AS {column}" if column in columns else f"{fallback} AS {column}"


def _is_limited_sale_active_from_row(row: dict) -> bool:
    if not row.get("limited_sale_enabled"):
        return False
    ends_at = row.get("limited_sale_ends_at")
    if not ends_at:
        return False
    now = datetime.now()
    starts_at = row.get("limited_sale_starts_at")
    if starts_at and now < starts_at:
        return False
    return now < ends_at


def _normal_public_price(row: dict, sale_field: str, fallback_field: str) -> float:
    sale_value = finite_float(row.get(sale_field), 0.0)
    if sale_value > 0:
        return sale_value
    return finite_float(row.get(fallback_field), 0.0)


def _effective_public_price(row: dict, limited_field: str, sale_field: str, fallback_field: str) -> float:
    if _is_limited_sale_active_from_row(row):
        return finite_float(row.get(limited_field), 0.0)
    return _normal_public_price(row, sale_field, fallback_field)


def _safe_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


async def _load_public_pricing_rows(db) -> list[dict]:
    columns = await _table_columns(db, "published_models")
    if not {"id", "model_id"}.issubset(columns):
        return []

    exprs = [
        "p.id AS id",
        "p.model_id AS model_id",
        _column_expr(columns, "p", "display_name", "NULL"),
        _column_expr(columns, "p", "category", "'chat'"),
        _column_expr(columns, "p", "is_hot", "FALSE"),
        _column_expr(columns, "p", "input_price", "0.0"),
        _column_expr(columns, "p", "output_price", "0.0"),
        _column_expr(columns, "p", "sale_input", "0.0"),
        _column_expr(columns, "p", "sale_output", "0.0"),
        _column_expr(columns, "p", "limited_sale_enabled", "FALSE"),
        _column_expr(columns, "p", "limited_sale_starts_at", "NULL"),
        _column_expr(columns, "p", "limited_sale_ends_at", "NULL"),
        _column_expr(columns, "p", "limited_sale_input", "0.0"),
        _column_expr(columns, "p", "limited_sale_output", "0.0"),
        _column_expr(columns, "p", "context_length", "8000"),
    ]
    where_clause = "COALESCE(p.is_published, FALSE) = TRUE" if "is_published" in columns else "TRUE"
    result = await db.execute(
        text(
            f"""
            SELECT {", ".join(exprs)}
            FROM published_models p
            WHERE {where_clause}
            ORDER BY p.model_id
            """
        )
    )
    return [dict(row) for row in result.mappings().all()]


async def _load_public_pricing_provider_map(db, published_model_ids: list[str]) -> dict[str, dict]:
    if not published_model_ids:
        return {}

    provider_columns = await _table_columns(db, "model_providers")
    channel_columns = await _table_columns(db, "channels")
    if not {"published_model_id", "channel_id"}.issubset(provider_columns):
        return {}
    if not {"id", "provider"}.issubset(channel_columns):
        return {}

    provider_active = "COALESCE(mp.is_active, TRUE) = TRUE" if "is_active" in provider_columns else "TRUE"
    channel_active = "COALESCE(c.is_active, TRUE) = TRUE" if "is_active" in channel_columns else "TRUE"
    statement = text(
        f"""
        SELECT mp.published_model_id AS published_model_id, c.provider AS provider
        FROM model_providers mp
        JOIN channels c ON c.id = mp.channel_id
        WHERE mp.published_model_id IN :published_model_ids
          AND {provider_active}
          AND {channel_active}
        """
    ).bindparams(bindparam("published_model_ids", expanding=True))
    result = await db.execute(statement, {"published_model_ids": published_model_ids})

    provider_map: dict[str, dict] = {}
    for row in result.mappings().all():
        model_id = row["published_model_id"]
        entry = provider_map.setdefault(model_id, {"providers": set(), "channel_count": 0})
        entry["channel_count"] += 1
        provider = row.get("provider")
        if provider:
            entry["providers"].add(provider)
    return provider_map


def _serialize_public_pricing_row(row: dict, provider_entry: dict | None = None) -> dict:
    provider_entry = provider_entry or {"providers": set(), "channel_count": 0}
    limited_sale_ends_at = row.get("limited_sale_ends_at")
    return {
        "model_name": row["model_id"],
        "display_name": row.get("display_name") or row["model_id"],
        "category": row.get("category") or "chat",
        "is_hot": bool(row.get("is_hot")),
        "input_price": _effective_public_price(row, "limited_sale_input", "sale_input", "input_price"),
        "output_price": _effective_public_price(row, "limited_sale_output", "sale_output", "output_price"),
        "normal_input_price": _normal_public_price(row, "sale_input", "input_price"),
        "normal_output_price": _normal_public_price(row, "sale_output", "output_price"),
        "limited_sale_active": _is_limited_sale_active_from_row(row),
        "limited_sale_ends_at": limited_sale_ends_at.isoformat() if limited_sale_ends_at else None,
        "context_length": _safe_int(row.get("context_length"), 8000) or 8000,
        "providers": sorted(provider_entry["providers"]),
        "channel_count": provider_entry["channel_count"],
    }


@app.get("/api/pricing")
async def public_pricing():
    """公开定价接口，返回所有已发布模型的定价信息（兼容 new-api 格式）"""

    async with async_session() as db:
        rows = await _load_public_pricing_rows(db)
        provider_map = await _load_public_pricing_provider_map(db, [row["id"] for row in rows])

    data = [_serialize_public_pricing_row(row, provider_map.get(row["id"])) for row in rows]
    return json_safe_value({"success": True, "data": data})


# Routes - 管理接口
app.include_router(auth_router, prefix="/api")
app.include_router(channels_router, prefix="/api/admin")
app.include_router(orgs_router, prefix="/api/admin")
app.include_router(model_policy_router, prefix="/api/admin")
app.include_router(users_router, prefix="/api/admin")
app.include_router(billing_router, prefix="/api/admin")
app.include_router(settings_router, prefix="/api/admin")
app.include_router(admin_tasks_router, prefix="/api/admin")
app.include_router(model_presets_router, prefix="/api/admin")
app.include_router(published_models_router, prefix="/api/admin")
app.include_router(admin_payments_router, prefix="/api/admin")
app.include_router(admin_account_ledger_router, prefix="/api/admin")
app.include_router(admin_recharge_records_router, prefix="/api/admin")
app.include_router(subscriptions_router, prefix="/api/admin")
app.include_router(distribution_router, prefix="/api/admin")
app.include_router(admin_invitations_router, prefix="/api/admin")
app.include_router(payment_router, prefix="/api")
app.include_router(invitations_router, prefix="/api")
app.include_router(feedback_router, prefix="/api")
app.include_router(system_notice_router, prefix="/api")
app.include_router(playground_router, prefix="/api")


@app.on_event("startup")
async def startup():
    _logger = logging.getLogger(__name__)

    # 检查 Redis 连接
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        await redis.ping()
        _logger.info("Redis connection OK")
    except Exception as e:
        _logger.warning(f"Redis connection failed: {e} — rate limiting and concurrency control will be degraded")

    await _run_startup_migrations_if_enabled()
    await _ensure_admin_user()
    try:
        from app.core.object_storage import check_video_storage
        storage_check = await run_in_threadpool(check_video_storage)
        storage_status = storage_check.get("status")
        if storage_status == "ok":
            _logger.info("Video object storage OK: bucket=%s", storage_check.get("bucket"))
        elif storage_status == "disabled":
            _logger.warning("Video object storage disabled: backend=%s", storage_check.get("backend"))
        else:
            _logger.error("Video object storage not ready: %s", storage_check)
    except Exception as e:
        _logger.error(f"Video object storage init failed: {e}")
    # 渠道成本以后台人工确认的数据为准，不再在启动时自动覆盖。
    if settings.ENABLE_SCHEDULER:
        start_scheduler()
    else:
        _logger.info("Scheduler disabled in this process")
    if not settings.ENABLE_REALTIME_API:
        _logger.info("Realtime API disabled: /v1/realtime is not exposed")
    _logger.info(f"OGLLMAPI started (env={settings.ENVIRONMENT})")


async def _run_startup_migrations_if_enabled():
    _logger = logging.getLogger(__name__)
    if not settings.RUN_STARTUP_MIGRATIONS:
        _logger.info("Startup database migrations disabled; run migration job before rollout")
        return
    await init_db()


@app.on_event("shutdown")
async def shutdown():
    import asyncio
    _logger = logging.getLogger(__name__)
    _logger.info("Shutting down OGLLMAPI...")

    stop_scheduler()
    # 关闭 HTTP 连接池（带超时保护）
    from app.core.http_pool import close_all
    try:
        await asyncio.wait_for(close_all(), timeout=10)
    except asyncio.TimeoutError:
        _logger.warning("HTTP pool close timed out after 10s")
    # 清理磁盘缓存
    from app.core.body_storage import cleanup_disk_cache
    try:
        await asyncio.wait_for(cleanup_disk_cache(), timeout=5)
    except asyncio.TimeoutError:
        _logger.warning("Disk cache cleanup timed out after 5s")
    _logger.info("Shutdown complete")


async def _ensure_admin_user():
    """确保管理员用户存在"""
    from app.models.user import User
    from app.core.auth import hash_password

    async with async_session() as db:
        result = await db.execute(select(User).where(User.username == settings.ADMIN_USERNAME))
        existing_admin = result.scalar_one_or_none()
        admin_email = (settings.ADMIN_EMAIL or f"{settings.ADMIN_USERNAME}@local.invalid").strip().lower()
        if not existing_admin:
            admin = User(
                id=str(uuid.uuid4()),
                username=settings.ADMIN_USERNAME,
                email=admin_email,
                hashed_password=hash_password(settings.ADMIN_PASSWORD),
                role="super_admin",
                group="unlimited",
            )
            db.add(admin)
            await db.commit()
            logging.getLogger(__name__).info(f"Created admin user: {settings.ADMIN_USERNAME}")
        elif not existing_admin.email or existing_admin.email == f"user-{existing_admin.id}@local.invalid":
            email = admin_email
            email_owner = await db.execute(
                select(User).where(func.lower(func.trim(User.email)) == email, User.id != existing_admin.id)
            )
            if email_owner.scalar_one_or_none():
                email = f"{settings.ADMIN_USERNAME}-{existing_admin.id}@local.invalid"
            existing_admin.email = email
            await db.commit()


async def _check_db(timeout: float = 0.5) -> str:
    import asyncio

    async def _ping():
        async with async_session() as db:
            await db.execute(select(1))

    try:
        await asyncio.wait_for(_ping(), timeout=timeout)
        return "ok"
    except Exception:
        return "unavailable"


async def _check_redis(timeout: float = 0.5) -> str:
    import asyncio

    async def _ping():
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        await redis.ping()

    try:
        await asyncio.wait_for(_ping(), timeout=timeout)
        return "ok"
    except Exception:
        return "unavailable"


@app.get("/livez", include_in_schema=False)
async def livez():
    from fastapi.responses import JSONResponse
    return JSONResponse(content={"status": "ok"})


@app.get("/readyz", include_in_schema=False)
async def readyz():
    from fastapi.responses import JSONResponse

    checks = {
        "db": await _check_db(timeout=settings.READYZ_DB_TIMEOUT_SECONDS),
        "redis": await _check_redis(timeout=settings.READYZ_REDIS_TIMEOUT_SECONDS),
    }
    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    code = 200 if status == "ok" else 503
    return JSONResponse(content={"status": status, "checks": checks}, status_code=code)


@app.get("/health")
async def health():
    checks = {"db": "ok", "redis": "ok"}
    status = "ok"

    # 检查数据库连接
    try:
        async with async_session() as db:
            await db.execute(select(1))
    except Exception:
        checks["db"] = "unavailable"
        status = "degraded"

    # 检查 Redis 连接
    try:
        from app.core.rate_limiter import get_redis
        redis = await get_redis()
        await redis.ping()
    except Exception:
        checks["redis"] = "unavailable"
        status = "degraded"

    # 视频生成结果依赖对象存储；配置错误时健康检查必须变红，避免静默退化成上游临时外链。
    try:
        from app.core.object_storage import check_video_storage
        storage_check = await run_in_threadpool(check_video_storage)
        checks["video_storage"] = storage_check
        if storage_check.get("status") in {"misconfigured", "unavailable"}:
            status = "degraded"
    except Exception as exc:
        checks["video_storage"] = {"status": "unavailable", "detail": str(exc)[:500]}
        status = "degraded"

    code = 200 if status == "ok" else 503
    from fastapi.responses import JSONResponse
    return JSONResponse(content={"status": status, "checks": checks}, status_code=code)


@app.get("/metrics", include_in_schema=False)
async def metrics():
    from app.core.metrics import metrics_response
    return metrics_response()


# 视频文件服务
from app.core.video_storage import VIDEO_PUBLIC_PATH
from app.core.object_storage import get_video_object


@app.get(f"{VIDEO_PUBLIC_PATH}" + "/{filename:path}", include_in_schema=False)
async def serve_video(filename: str):
    try:
        data, content_type = await run_in_threadpool(get_video_object, filename)
        return Response(content=data, media_type=content_type)
    except Exception:
        raise HTTPException(status_code=404, detail="视频不存在")


EXAMPLE_ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage", "example-assets")


@app.get("/api/example-assets/{filepath:path}", include_in_schema=False)
async def serve_example_asset(filepath: str):
    safe_path = os.path.abspath(os.path.join(EXAMPLE_ASSET_DIR, filepath))
    base_path = os.path.abspath(EXAMPLE_ASSET_DIR)
    if not safe_path.startswith(base_path + os.sep) and safe_path != base_path:
        raise HTTPException(status_code=400, detail="非法路径")
    if not os.path.exists(safe_path) or not os.path.isfile(safe_path):
        raise HTTPException(status_code=404, detail="示例文件不存在")
    return FileResponse(safe_path)


# 前端静态文件 - 用独立子应用挂载，避免覆盖 API 路由
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "web", "dist")
STATIC_ASSETS_DIR = os.path.join(STATIC_DIR, "assets")
if os.path.isdir(STATIC_DIR) and os.path.isfile(os.path.join(STATIC_DIR, "index.html")):
    from starlette.applications import Starlette
    from starlette.routing import Mount, Route
    from starlette.responses import FileResponse as StarletteFileResponse

    async def _serve_index(request):
        response = StarletteFileResponse(os.path.join(STATIC_DIR, "index.html"))
        # SPA 入口禁止长期缓存，避免部署后浏览器继续使用旧的 chunk 清单。
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    async def _serve_og_logo(request):
        response = StarletteFileResponse(os.path.join(STATIC_DIR, "og-logo.svg"), media_type="image/svg+xml")
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    frontend_routes = [
        Route("/og-logo.svg", endpoint=_serve_og_logo),
        Route("/{path:path}", endpoint=_serve_index),
    ]
    if os.path.isdir(STATIC_ASSETS_DIR):
        frontend_routes.insert(0, Mount("/assets", app=StaticFiles(directory=STATIC_ASSETS_DIR)))

    frontend = Starlette(routes=frontend_routes)
    app.mount("/", frontend)
else:
    @app.get("/")
    async def root():
        return {"name": "OG AI Center", "version": "2.0.0", "docs": "/docs"}
