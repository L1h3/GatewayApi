"""标准化错误码体系

参考 new-api 的错误分类，区分可重试/不可重试错误，
支持客户端智能重试决策。
"""

from enum import IntEnum


class ErrorCode(IntEnum):
    """业务错误码"""
    # 通用
    OK = 0
    UNKNOWN = 1000
    INVALID_REQUEST = 1001
    MISSING_PARAMETER = 1002

    # 认证与权限 (2xxx)
    AUTH_FAILED = 2001
    TOKEN_EXPIRED = 2002
    API_KEY_INVALID = 2003
    API_KEY_EXPIRED = 2004
    API_KEY_DISABLED = 2005
    PERMISSION_DENIED = 2006
    USER_DISABLED = 2007
    ORG_DISABLED = 2008
    IP_NOT_ALLOWED = 2009
    MODEL_NOT_ALLOWED = 2010

    # 额度与限流 (3xxx)
    QUOTA_EXCEEDED = 3001
    RATE_LIMITED = 3002
    ORG_RATE_LIMITED = 3003
    GLOBAL_RATE_LIMITED = 3004
    BALANCE_INSUFFICIENT = 3005
    ORG_BALANCE_INSUFFICIENT = 3006
    SUBSCRIPTION_QUOTA_EXCEEDED = 3007
    SUBSCRIPTION_EXPIRED = 3008

    # 渠道错误 (4xxx)
    NO_AVAILABLE_CHANNEL = 4001
    CHANNEL_ALL_FAILED = 4002
    CHANNEL_TIMEOUT = 4003
    CHANNEL_AUTH_ERROR = 4004
    CHANNEL_QUOTA_EXCEEDED = 4005
    CHANNEL_RATE_LIMITED = 4006
    CHANNEL_UNAVAILABLE = 4007
    CHANNEL_BAD_RESPONSE = 4008

    # 上游错误 (5xxx)
    UPSTREAM_ERROR = 5001
    UPSTREAM_TIMEOUT = 5002
    UPSTREAM_OVERLOADED = 5003
    CONTENT_FILTERED = 5004
    MODEL_NOT_FOUND = 5005

    # 任务错误 (6xxx)
    TASK_NOT_FOUND = 6001
    TASK_FAILED = 6002
    TASK_EXPIRED = 6003
    TASK_CANCELLED = 6004


class ChannelErrorType:
    """渠道错误分类 — 决定是否重试和是否自动禁用"""

    # 可重试的临时性错误
    RETRYABLE_ERRORS = {
        ErrorCode.CHANNEL_TIMEOUT,
        ErrorCode.UPSTREAM_TIMEOUT,
        ErrorCode.UPSTREAM_OVERLOADED,
        ErrorCode.CHANNEL_RATE_LIMITED,
    }

    # 需要自动禁用渠道的致命错误
    FATAL_ERRORS = {
        ErrorCode.CHANNEL_AUTH_ERROR,
        ErrorCode.CHANNEL_QUOTA_EXCEEDED,
    }

    # 不应重试的客户端错误
    CLIENT_ERRORS = {
        ErrorCode.CONTENT_FILTERED,
        ErrorCode.MODEL_NOT_FOUND,
        ErrorCode.INVALID_REQUEST,
    }

    # HTTP 状态码 -> 错误码映射
    STATUS_CODE_MAP = {
        400: ErrorCode.INVALID_REQUEST,
        401: ErrorCode.CHANNEL_AUTH_ERROR,
        403: ErrorCode.CHANNEL_AUTH_ERROR,
        404: ErrorCode.MODEL_NOT_FOUND,
        429: ErrorCode.CHANNEL_RATE_LIMITED,
        500: ErrorCode.UPSTREAM_ERROR,
        502: ErrorCode.UPSTREAM_ERROR,
        503: ErrorCode.UPSTREAM_OVERLOADED,
        504: ErrorCode.UPSTREAM_TIMEOUT,
    }

    # 上游错误消息关键词 -> 错误码
    MESSAGE_KEYWORDS = {
        "insufficient_quota": ErrorCode.CHANNEL_QUOTA_EXCEEDED,
        "billing_hard_limit_reached": ErrorCode.CHANNEL_QUOTA_EXCEEDED,
        "rate_limit": ErrorCode.CHANNEL_RATE_LIMITED,
        "overloaded": ErrorCode.UPSTREAM_OVERLOADED,
        "content_policy": ErrorCode.CONTENT_FILTERED,
        "safety": ErrorCode.CONTENT_FILTERED,
    }

    @classmethod
    def classify(cls, status_code: int = 0, error_message: str = "") -> ErrorCode:
        """根据 HTTP 状态码和错误消息分类错误"""
        msg_lower = error_message.lower()
        for keyword, code in cls.MESSAGE_KEYWORDS.items():
            if keyword in msg_lower:
                return code
        if status_code in cls.STATUS_CODE_MAP:
            return cls.STATUS_CODE_MAP[status_code]
        return ErrorCode.UPSTREAM_ERROR

    @classmethod
    def is_retryable(cls, code: ErrorCode) -> bool:
        return code in cls.RETRYABLE_ERRORS

    @classmethod
    def should_disable_channel(cls, code: ErrorCode) -> bool:
        return code in cls.FATAL_ERRORS

    @classmethod
    def is_client_error(cls, code: ErrorCode) -> bool:
        return code in cls.CLIENT_ERRORS


class APIError(Exception):
    """标准 API 错误"""

    def __init__(self, code: ErrorCode, message: str, http_status: int = 500):
        self.code = code
        self.message = message
        self.http_status = http_status
        super().__init__(message)

    def to_dict(self) -> dict:
        return {
            "error": {
                "code": self.code.value,
                "type": self.code.name.lower(),
                "message": self.message,
            }
        }
