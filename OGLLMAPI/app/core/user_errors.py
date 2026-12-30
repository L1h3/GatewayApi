"""User-facing error normalization for model calls."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx


_SENSITIVE_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{12,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.I),
    re.compile(r"(api[_-]?key['\"\s:=]+)[^,'\"\s]+", re.I),
]


def _extract_message_from_payload(payload: Any) -> str:
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            for key in ("message", "detail", "reason", "code"):
                value = error.get(key)
                if value:
                    return str(value)
        if isinstance(error, str):
            return error
        for key in ("message", "detail", "reason", "error_message"):
            value = payload.get(key)
            if isinstance(value, (str, int, float)):
                return str(value)
            if isinstance(value, dict):
                nested = _extract_message_from_payload(value)
                if nested:
                    return nested
    if isinstance(payload, list) and payload:
        return _extract_message_from_payload(payload[0])
    return ""


def _extract_httpx_response_message(response: httpx.Response | None) -> str:
    if response is None:
        return ""
    try:
        return _extract_message_from_payload(response.json())
    except Exception:
        try:
            return (response.text or "").strip()
        except httpx.ResponseNotRead:
            reason = getattr(response, "reason_phrase", "") or ""
            return f"HTTP {response.status_code} {reason}".strip()
        except Exception:
            return f"HTTP {response.status_code}".strip()


def _strip_internal_noise(message: str) -> str:
    text = str(message or "").strip()
    if not text:
        return ""

    # Common wrappers from SDKs/httpx.
    text = re.sub(r"^Error code:\s*\d+\s*-\s*", "", text, flags=re.I).strip()
    text = re.sub(r"^HTTPStatusError:\s*", "", text, flags=re.I).strip()
    text = re.sub(r"^(Client|Server) error '\d+ [^']+' for url '[^']+'", "", text, flags=re.I).strip()
    text = re.sub(r"For more information check: https?://\S+", "", text, flags=re.I).strip()

    # Try to extract a nested JSON/dict payload that many SDKs append after "- ".
    candidate = text
    if " - " in candidate:
        candidate = candidate.split(" - ", 1)[1].strip()
    if candidate.startswith("{") or candidate.startswith("["):
        try:
            parsed = json.loads(candidate.replace("'", '"'))
            nested = _extract_message_from_payload(parsed)
            if nested:
                text = nested
        except Exception:
            try:
                parsed = json.loads(candidate)
                nested = _extract_message_from_payload(parsed)
                if nested:
                    text = nested
            except Exception:
                pass

    text = re.sub(r"\s+", " ", text).strip()
    for pattern in _SENSITIVE_PATTERNS:
        text = pattern.sub(r"\1***" if pattern.pattern.startswith("(api") else "***", text)
    return text


def concise_model_error(error: Exception | str | None, fallback: str = "模型调用失败", max_len: int = 220) -> str:
    """Return a short, safe, user-facing reason for an upstream/model failure."""
    if error is None:
        raw = ""
        status_code = 0
    elif isinstance(error, httpx.HTTPStatusError):
        status_code = error.response.status_code if error.response else 0
        raw = _extract_httpx_response_message(error.response) or str(error)
    elif isinstance(error, httpx.TimeoutException):
        return "上游响应超时"
    elif isinstance(error, httpx.ConnectError):
        return "上游连接失败"
    elif isinstance(error, httpx.RequestError):
        raw = str(error)
        status_code = 0
    else:
        raw = str(error or "")
        status_code = 0

    parsed_status = 0
    status_match = re.match(r"^\s*HTTP\s+(\d{3})\s*[:：-]?\s*(.*)$", str(raw or ""), flags=re.I)
    if status_match:
        parsed_status = int(status_match.group(1))
        raw = status_match.group(2) or raw

    text = _strip_internal_noise(raw) or fallback
    status_code = status_code or parsed_status
    lower = text.lower()

    if "响应内容为空" in text or "空响应" in text or "empty" in lower:
        # 「空响应」也要命中：非流式路径抛出的「模型返回空响应，已自动标记
        # 为不可用」若不归一化，会绕过渠道熔断的空响应豁免名单，把思考
        # 模型 token 耗尽误计入渠道故障。
        text = "响应内容为空"
    elif any(k in lower for k in ("insufficient_quota", "quota", "no credit", "余额不足", "额度不足")):
        # 配额用尽（OpenAI 等也用 429 返回）要先于限流判断，否则会被误归为限流。
        text = "上游额度不足"
    elif status_code == 429 or any(k in lower for k in ("rate limit", "too many requests", "429", "限流")):
        # 保留上游原文（如智谱「您的账户已达到速率限制，请您控制请求频率」）：
        # 下游需要据此区分账号额度/频率问题与渠道故障。统一前缀保证仍命中
        # is_upstream_rate_limit_error，不会计入渠道熔断。智谱文案不含
        # 「限流/rate limit」关键词，必须同时按状态码判断；已归一化的文案
        # 再次经过本函数（model_recheck_guidance 会二次归一化）时保持原样。
        if text.startswith("上游限流"):
            pass
        elif text and text != fallback:
            text = f"上游限流（HTTP 429）：{text}"
        else:
            text = "上游限流，请稍后重试"
    elif any(k in lower for k in ("invalid api key", "unauthorized", "forbidden", "401", "403", "鉴权", "认证")):
        text = "渠道鉴权失败"
    elif any(k in lower for k in ("model not found", "model_not_found", "does not exist", "not supported", "404", "模型不存在")):
        text = "上游模型不存在或未开通"
    elif any(k in lower for k in ("timeout", "timed out", "超时")):
        text = "上游响应超时"
    elif any(k in lower for k in ("content_policy", "safety", "内容安全", "敏感")):
        text = "内容安全策略拦截"
    elif status_code >= 500:
        text = f"上游服务异常（HTTP {status_code}）" if text == fallback else f"上游服务异常：{text}"
    elif status_code >= 400:
        text = f"上游请求失败（HTTP {status_code}）：{text}"

    if len(text) > max_len:
        return text[:max_len].rstrip() + "..."
    return text


def model_recheck_guidance(model_name: str, reason: str | None = None) -> str:
    clean_reason = concise_model_error(reason, "所有渠道均不可用") if reason else ""
    suffix = f"原因：{clean_reason}。" if clean_reason else ""
    return (
        f"模型 {model_name} 当前所有渠道都不可用。"
        f"请先到模型市场对该模型重新检测；如果复检后仍报错，请联系管理员检查渠道配置。"
        f"{suffix}"
    )


# 空响应/客户端中断只是表象，不是根因：思考模型 token 耗尽、上游限流后的
# 空包都可能被归一化成这些文案。所有渠道都失败时必须用真实上游错误
# （限流/配额/鉴权/5xx）作为对外原因，否则最后一次尝试的「响应内容为空」
# 会掩盖前一个渠道的 429 等真实原因。
_UNINFORMATIVE_FAILURE_MARKERS = ("响应内容为空", "空响应", "流式响应内容为空", "客户端中断")


def pick_primary_failure_reason(reasons: list[str] | None, last_error: str | None = None) -> str | None:
    """多渠道全部失败时选择对外展示的主因：优先最近一次真实上游错误。"""
    ordered = [str(r).strip() for r in (reasons or []) if r and str(r).strip()]
    informative = [r for r in ordered if not any(m in r for m in _UNINFORMATIVE_FAILURE_MARKERS)]
    if informative:
        return informative[-1]
    return last_error or (ordered[-1] if ordered else None)


# 上游限流的常见文案。注意智谱返回的是「速率限制」，不含「限流」子串，
# 必须单独列出；concise_model_error 归一化后的「上游限流」也要覆盖。
_RATE_LIMIT_MARKERS = (
    "http 429",
    "上游限流",
    "速率限制",
    "rate limit",
    "too many requests",
)

# 客户端主动断开等不应计入渠道健康的错误文案（与 usage_logs.error_message 对应）
NON_BREAKER_ERROR_PATTERNS = (
    "%http 429%",
    "%上游限流%",
    "%速率限制%",
    "%rate limit%",
    "%too many requests%",
    "%客户端中断%",
    # 请求载荷校验错误（坏报文在任何渠道都会被拒）同样不代表渠道故障
    "%must be followed by tool messages%",
    "%insufficient tool messages%",
    "%tool_call_id%",
)


def is_upstream_rate_limit_error(reason: str | None) -> bool:
    """判断错误文案是否属于上游限流（429）。

    限流说明账号并发/频率打满，渠道本身是健康的，不应计入渠道熔断。
    """
    if not reason:
        return False
    lower = str(reason).lower()
    return any(marker in lower for marker in _RATE_LIMIT_MARKERS)


# 请求载荷校验类错误（HTTP 400）：同一个报文在任何渠道都会被拒，错误源头
# 是客户端会话（例如对话历史里 assistant 的 tool_calls 后缺失对应 tool
# 结果——会话中断/历史压缩后常见）。渠道本身健康，计入熔断会让一个用户
# 的坏会话把整个渠道打下线（2026-10-27 deepseek 官方渠道事故）。
_REQUEST_PAYLOAD_ERROR_MARKERS = (
    "must be followed by tool messages",
    "insufficient tool messages",
    "tool_call_id",
    "tool_calls must be",
)


_QUOTA_WINDOW_MARKERS = (
    "每周",
    "每月",
    "使用上限",
    "小时的使用上限",
    "限额将在",
    "quota",
)

_RESET_TS_RE = re.compile(r"限额将在\s*(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})\s*重置")


def is_quota_exhausted_error(reason: str | None) -> bool:
    """判断是否为套餐额度窗口耗尽（周/月/5小时上限），而非瞬时频率限流。

    这类错误在窗口重置前不会恢复，60 秒退避毫无意义，应退避到重置时间。
    """
    if not reason:
        return False
    lower = str(reason)
    return any(marker in lower for marker in _QUOTA_WINDOW_MARKERS)


def quota_reset_backoff_seconds(reason: str | None, cap_seconds: int = 86400) -> int | None:
    """从上游 429 文案解析「限额将在 YYYY-MM-DD HH:MM:SS 重置」，返回退避秒数。

    上游时间按 Asia/Shanghai 解释；解析失败返回 None，由调用方用默认值。
    """
    match = _RESET_TS_RE.search(str(reason or ""))
    if not match:
        return None
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        reset_at = datetime.strptime(match.group(1).replace("T", " "), "%Y-%m-%d %H:%M:%S")
        reset_at = reset_at.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
        delta = (reset_at - datetime.now(tz=ZoneInfo("Asia/Shanghai"))).total_seconds()
        return int(max(60, min(delta, cap_seconds)))
    except Exception:
        return None


def is_request_payload_error(reason: str | None) -> bool:
    """判断错误是否属于请求载荷问题（不计入渠道熔断）。"""
    if not reason:
        return False
    lower = str(reason).lower()
    return any(marker in lower for marker in _REQUEST_PAYLOAD_ERROR_MARKERS)
