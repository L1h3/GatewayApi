from __future__ import annotations

import json
import logging
import os
import re
import sys
from contextvars import Token, ContextVar
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import Any
from zoneinfo import ZoneInfo


LOG_CONTEXT_KEYS = (
    "request_id",
    "method",
    "path",
    "client_ip",
    "user_agent",
    "user_id",
    "org_id",
    "api_key_id",
    "role",
)

_LOG_CONTEXT: ContextVar[dict[str, str] | None] = ContextVar(
    "ogllmapi_log_context",
    default=None,
)
_LOG_TIMEZONE = ZoneInfo("Asia/Shanghai")
_CONFIGURED = False
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*Bearer\s+)([^\s,;}]+)"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(Bearer\s+)(sk-[A-Za-z0-9_\-]{8,})"), r"\1[REDACTED]"),
    (re.compile(r"(sk-[A-Za-z0-9_\-]{8,})"), "[REDACTED]"),
    (
        re.compile(
            r"(?i)([\"']?(?:api[_-]?key|secret(?:[_-]?key)?|password|access[_-]?token|"
            r"refresh[_-]?token|jwt[_-]?secret[_-]?key)[\"']?\s*[:=]\s*[\"']?)([^\"'\s,;}]+)"
        ),
        r"\1[REDACTED]",
    ),
]


def _to_context_value(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) > 300:
        return text[:300] + "...[truncated]"
    return text


def get_log_context() -> dict[str, str]:
    return dict(_LOG_CONTEXT.get() or {})


def bind_log_context(**values: Any) -> Token[dict[str, str] | None]:
    context = get_log_context()
    for key, value in values.items():
        if key not in LOG_CONTEXT_KEYS:
            continue
        text = _to_context_value(value)
        if text is not None:
            context[key] = text
    return _LOG_CONTEXT.set(context)


def set_log_context(**values: Any) -> None:
    context = get_log_context()
    for key, value in values.items():
        if key not in LOG_CONTEXT_KEYS:
            continue
        text = _to_context_value(value)
        if text is not None:
            context[key] = text
    _LOG_CONTEXT.set(context)


def reset_log_context(token: Token[dict[str, str] | None]) -> None:
    _LOG_CONTEXT.reset(token)


def redact_text(value: str) -> str:
    redacted = value
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        context = _LOG_CONTEXT.get() or {}
        for key in LOG_CONTEXT_KEYS:
            if not hasattr(record, key):
                setattr(record, key, context.get(key, "-"))
        return True


class SensitiveDataFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        redacted = redact_text(message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, _LOG_TIMEZONE).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "location": f"{record.pathname}:{record.lineno}",
            "function": record.funcName,
        }
        for key in LOG_CONTEXT_KEYS:
            value = getattr(record, key, "-")
            data[key] = None if value == "-" else value
        for key in ("event", "status_code", "duration_ms"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        if record.exc_info:
            data["exception"] = redact_text(self.formatException(record.exc_info))
        if record.stack_info:
            data["stack"] = redact_text(self.formatStack(record.stack_info))
        return json.dumps(data, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        timestamp = self.formatTime(record, self.datefmt)
        parts = [
            timestamp,
            record.levelname,
            f"{record.name}:{record.lineno}",
        ]
        context_parts = []
        for key in LOG_CONTEXT_KEYS:
            value = getattr(record, key, "-")
            if value != "-":
                context_parts.append(f"{key}={value}")
        for key in ("event", "status_code", "duration_ms"):
            if hasattr(record, key):
                context_parts.append(f"{key}={getattr(record, key)}")
        if context_parts:
            parts.append(" ".join(context_parts))
        parts.append(record.getMessage())
        message = " ".join(parts)
        if record.exc_info:
            message += "\n" + redact_text(self.formatException(record.exc_info))
        if record.stack_info:
            message += "\n" + redact_text(self.formatStack(record.stack_info))
        return message


def _log_level_from_env() -> int:
    raw = os.getenv("LOG_LEVEL", "INFO").upper()
    return getattr(logging, raw, logging.INFO)


def _formatter_from_env() -> logging.Formatter:
    if os.getenv("LOG_FORMAT", "text").lower() == "json":
        return JsonFormatter()
    return TextFormatter(datefmt="%Y-%m-%d %H:%M:%S")


def _add_filters(handler: logging.Handler) -> None:
    if not any(isinstance(item, ContextFilter) for item in handler.filters):
        handler.addFilter(ContextFilter())
    if not any(isinstance(item, SensitiveDataFilter) for item in handler.filters):
        handler.addFilter(SensitiveDataFilter())


def _add_rotating_file_handler(
    *,
    root: logging.Logger,
    path: str,
    level: int,
    formatter: logging.Formatter,
    max_bytes: int,
    backup_count: int,
    marker: str,
) -> bool:
    if not path or any(getattr(handler, marker, "") == path for handler in root.handlers):
        return False
    try:
        log_dir = os.path.dirname(path)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        setattr(file_handler, marker, path)
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        _add_filters(file_handler)
        root.addHandler(file_handler)
        return True
    except OSError as exc:
        logging.getLogger(__name__).warning("Failed to configure log file=%s: %s", path, exc)
        return False


def configure_logging() -> None:
    global _CONFIGURED

    level = _log_level_from_env()
    formatter = _formatter_from_env()
    root = logging.getLogger()
    root.setLevel(level)

    if not root.handlers:
        root.addHandler(logging.StreamHandler(sys.stdout))

    for handler in root.handlers:
        handler.setLevel(level)
        handler.setFormatter(formatter)
        _add_filters(handler)

    log_file = os.getenv("LOG_FILE", "").strip()
    log_max_bytes = int(os.getenv("LOG_FILE_MAX_BYTES", str(100 * 1024 * 1024)))
    log_backup_count = int(os.getenv("LOG_FILE_BACKUP_COUNT", "10"))
    _add_rotating_file_handler(
        root=root,
        path=log_file,
        level=level,
        formatter=formatter,
        max_bytes=log_max_bytes,
        backup_count=log_backup_count,
        marker="_ogllmapi_log_file",
    )

    error_log_file = os.getenv("ERROR_LOG_FILE", "").strip()
    error_log_max_bytes = int(os.getenv("ERROR_LOG_FILE_MAX_BYTES", str(log_max_bytes)))
    error_log_backup_count = int(os.getenv("ERROR_LOG_FILE_BACKUP_COUNT", str(log_backup_count)))
    _add_rotating_file_handler(
        root=root,
        path=error_log_file,
        level=logging.ERROR,
        formatter=formatter,
        max_bytes=error_log_max_bytes,
        backup_count=error_log_backup_count,
        marker="_ogllmapi_error_log_file",
    )

    for logger_name in ("uvicorn", "uvicorn.error", "gunicorn.error", "gunicorn.access"):
        logging.getLogger(logger_name).setLevel(level)

    if not _CONFIGURED:
        logging.getLogger(__name__).info(
            "Logging configured: format=%s level=%s file=%s",
            os.getenv("LOG_FORMAT", "text").lower(),
            logging.getLevelName(level),
            f"{log_file or '-'} error_file={error_log_file or '-'}",
        )
    _CONFIGURED = True
