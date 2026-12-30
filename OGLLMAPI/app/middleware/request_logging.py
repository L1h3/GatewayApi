import time
import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.request_id import normalize_request_id
from app.core.logging import bind_log_context, reset_log_context, set_log_context
from app.core.metrics import (
    http_requests_total,
    http_request_duration_seconds,
    http_requests_in_progress,
)

logger = logging.getLogger("ogllmapi.access")

# 不需要记录指标的路径，避免指标污染
_EXCLUDED_PATHS = {"/health", "/livez", "/readyz", "/metrics"}


def _sync_actor_context(request: Request) -> None:
    set_log_context(
        user_id=getattr(request.state, "user_id", None),
        org_id=getattr(request.state, "org_id", None),
        api_key_id=getattr(request.state, "api_key_id", None),
        role=getattr(request.state, "role", None),
    )


def _sync_actor_context(request: Request) -> None:
    set_log_context(
        user_id=getattr(request.state, "user_id", None),
        org_id=getattr(request.state, "org_id", None),
        api_key_id=getattr(request.state, "api_key_id", None),
        role=getattr(request.state, "role", None),
    )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 请求追踪: 优先使用客户端传递的 X-Request-Id，否则自动生成
        request_id = normalize_request_id(request.headers.get("X-Request-Id"))
        # 将 request_id 存储在 request.state 中，供下游使用
        request.state.request_id = request_id
        start_time = time.time()

        path = request.url.path
        method = request.method
        should_record = path not in _EXCLUDED_PATHS
        client_ip = request.client.host if request.client else "-"
        user_agent = request.headers.get("User-Agent", "")
        if len(user_agent) > 200:
            user_agent = user_agent[:200] + "...[truncated]"
        context_token = bind_log_context(
            request_id=request_id,
            method=method,
            path=path,
            client_ip=client_ip,
            user_agent=user_agent,
        )

        try:
            if should_record:
                http_requests_in_progress.inc()

            try:
                response = await call_next(request)
            except Exception:
                duration = time.time() - start_time
                duration_ms = int(duration * 1000)
                if should_record:
                    http_requests_in_progress.dec()
                    http_requests_total.labels(
                        method=method,
                        path=path,
                        status_code=500,
                    ).inc()
                    http_request_duration_seconds.labels(
                        method=method,
                        path=path,
                    ).observe(duration)
                _sync_actor_context(request)
                logger.exception(
                    "http_request_failed",
                    extra={"event": "http_request", "status_code": 500, "duration_ms": duration_ms},
                )
                raise

            duration = time.time() - start_time
            duration_ms = int(duration * 1000)

            if should_record:
                http_requests_in_progress.dec()
                http_requests_total.labels(
                    method=method,
                    path=path,
                    status_code=response.status_code,
                ).inc()
                http_request_duration_seconds.labels(
                    method=method,
                    path=path,
                ).observe(duration)

            _sync_actor_context(request)
            log_request = logger.error if response.status_code >= 500 else logger.info
            log_request(
                "http_request",
                extra={
                    "event": "http_request",
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )

            response.headers["X-Request-Id"] = request_id
            return response
        finally:
            reset_log_context(context_token)
