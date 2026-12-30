import re
from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator


def _normalize_email(value: str) -> str:
    return value.strip().lower()


def _validate_email_basic(email: str) -> str:
    email = _normalize_email(email)
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise ValueError("邮箱格式不正确")
    return email


def _validate_password_strength(password: str) -> str:
    """密码强度校验：至少 8 位，包含大写、小写、数字"""
    if len(password) < 8:
        raise ValueError("密码长度至少 8 位")
    if not re.search(r"[A-Z]", password):
        raise ValueError("密码必须包含至少一个大写字母")
    if not re.search(r"[a-z]", password):
        raise ValueError("密码必须包含至少一个小写字母")
    if not re.search(r"\d", password):
        raise ValueError("密码必须包含至少一个数字")
    return password


# ============ Auth ============

class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class RegisterCodeRequest(BaseModel):
    email: str = Field(min_length=5, max_length=100)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_basic(v)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=8)
    email: str = Field(min_length=5, max_length=100)
    verification_code: str = Field(min_length=6, max_length=6)
    ref_code: str | None = Field(default=None, max_length=32)
    invite_code: str | None = Field(default=None, max_length=32)
    device_fingerprint_hash: str | None = Field(default=None, max_length=128)
    accepted_terms: bool = False
    accepted_privacy: bool = False
    legal_versions: dict[str, str] = Field(default_factory=dict)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_password_strength(v)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_basic(v)

    @field_validator("verification_code")
    @classmethod
    def check_code(cls, v: str) -> str:
        code = v.strip()
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("验证码必须为 6 位数字")
        return code

    @field_validator("ref_code")
    @classmethod
    def check_ref_code(cls, v: str | None) -> str | None:
        if v is None:
            return None
        code = v.strip().upper()
        return code or None

    @field_validator("invite_code")
    @classmethod
    def check_invite_code(cls, v: str | None) -> str | None:
        if v is None:
            return None
        code = v.strip().upper()
        return code or None

    @field_validator("device_fingerprint_hash")
    @classmethod
    def check_device_fingerprint_hash(cls, v: str | None) -> str | None:
        if v is None:
            return None
        value = v.strip()
        if not value:
            return None
        if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", value):
            raise ValueError("设备标识格式不正确")
        return value


class PasswordResetCodeRequest(BaseModel):
    email: str = Field(min_length=5, max_length=100)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_basic(v)


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=5, max_length=100)
    verification_code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=8)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_basic(v)

    @field_validator("verification_code")
    @classmethod
    def check_code(cls, v: str) -> str:
        code = v.strip()
        if not re.fullmatch(r"\d{6}", code):
            raise ValueError("验证码必须为 6 位数字")
        return code

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_password_strength(v)


# ============ Organization ============

class OrgCreate(BaseModel):
    name: str = Field(max_length=100)
    type: str = Field(default="internal", pattern="^(internal|external)$")
    balance: float = 0.0
    quota: float = -1
    rate_limit: int = 300
    description: str | None = None
    # 可选：同时创建初始组织管理员
    admin_username: str | None = Field(None, min_length=2, max_length=50)
    admin_email: str | None = Field(None, min_length=5, max_length=100)
    admin_password: str | None = Field(None, min_length=8)

    @field_validator("admin_email")
    @classmethod
    def check_admin_email(cls, v: str | None) -> str | None:
        if v is not None:
            return _validate_email_basic(v)
        return v

    @field_validator("admin_password")
    @classmethod
    def check_admin_password(cls, v: str | None) -> str | None:
        if v is not None:
            return _validate_password_strength(v)
        return v

    @model_validator(mode="after")
    def check_admin_fields(self):
        admin_values = (self.admin_username, self.admin_email, self.admin_password)
        if any(admin_values) and not all(admin_values):
            raise ValueError("创建初始管理员需同时填写用户名、邮箱和密码")
        return self

class OrgUpdate(BaseModel):
    name: str | None = None
    balance: float | None = None
    quota: float | None = None
    rate_limit: int | None = None
    is_active: bool | None = None
    description: str | None = None

class OrgResponse(BaseModel):
    id: str
    name: str
    type: str
    balance: float
    quota: float
    rate_limit: int
    is_active: bool
    description: str | None
    created_at: datetime
    user_count: int = 0
    key_count: int = 0
    month_usage: float = 0.0

    model_config = {"from_attributes": True}


# ============ User ============

class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=8)
    email: str = Field(min_length=5, max_length=100)
    role: str = "user"
    distribution_role: str | None = None
    org_id: str | None = None
    create_api_key: bool = False

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_password_strength(v)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email_basic(v)

    @field_validator("distribution_role")
    @classmethod
    def check_distribution_role(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        if v not in {"sales_rep", "channel_owner", "channel_admin"}:
            raise ValueError("不支持的分销身份")
        return v

class UserUpdate(BaseModel):
    email: str | None = Field(None, min_length=5, max_length=100)
    password: str | None = Field(None, min_length=8)
    role: str | None = None
    distribution_role: str | None = None
    org_id: str | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str | None) -> str | None:
        if v is not None:
            return _validate_email_basic(v)
        return v

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str | None) -> str | None:
        if v is not None:
            return _validate_password_strength(v)
        return v

    @field_validator("distribution_role")
    @classmethod
    def check_distribution_role(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        if v not in {"sales_rep", "channel_owner", "channel_admin"}:
            raise ValueError("不支持的分销身份")
        return v

class UserResponse(BaseModel):
    id: str
    username: str
    email: str | None
    role: str
    distribution_role: str | None = None
    org_id: str | None
    org_name: str | None = None
    balance: float = 0.0
    org_balance: float | None = None
    org_quota: float | None = None
    is_active: bool
    can_create_key: bool = True
    has_active_key: bool = False
    usage_total_requests: int = 0
    usage_total_tokens: int = 0
    usage_total_charge: float = 0.0
    usage_month_requests: int = 0
    usage_month_tokens: int = 0
    usage_month_charge: float = 0.0
    distribution_roles: list[dict] = Field(default_factory=list)
    distribution_permissions: dict = Field(default_factory=dict)
    created_api_key: str | None = None
    created_api_key_name: str | None = None
    created_at: datetime
    gifted_amount: float | None = None
    initial_api_key: str | None = None  # 仅创建时返回一次

    model_config = {"from_attributes": True}


# ============ API Key ============

class ApiKeyCreate(BaseModel):
    name: str = Field(max_length=100)
    allowed_models: list[str] | None = None
    allowed_ips: list[str] | None = None
    rate_limit: int | None = None   # None = 使用系统设置 default_rpm
    quota: float | None = None      # None = 使用系统设置 default_quota
    expires_at: datetime | None = None
    charge_mode: str = "auto"

class ApiKeySettingsUpdate(BaseModel):
    rate_limit: int | None = Field(default=None, ge=1, le=10000)
    quota: float | None = Field(default=None, ge=-1)

class ApiKeyResponse(BaseModel):
    id: str
    name: str
    key: str
    user_id: str
    username: str | None = None
    org_id: str | None
    allowed_models: list | None
    allowed_ips: list | None = None
    rate_limit: int
    quota: float
    used_amount: float
    is_active: bool
    invalid_reason: str | None = None
    expires_at: datetime | None
    created_at: datetime
    last_used_at: datetime | None
    charge_mode: str = "auto"

    model_config = {"from_attributes": True}


# ============ Channel ============

class ChannelCreate(BaseModel):
    name: str = Field(max_length=100)
    provider: str
    base_url: str
    api_key: str
    priority: int = 0
    weight: int = 1
    rate_limit: int = 0
    daily_limit: int = 0
    max_failures: int = 3
    balance: float | None = None
    balance_account_type: str = "third_party"
    balance_monitoring_mode: str = "disabled"
    balance_unit: str | None = "CNY"
    balance_sync_interval_seconds: int = 1800
    reported_balance: float | None = None
    reported_balance_currency: str | None = "CNY"
    reported_balance_source: str | None = "manual"
    low_balance_threshold: float | None = 200.0
    critical_balance_threshold: float | None = 50.0
    balance_check_enabled: bool = False
    auto_disable_on_exhausted: bool = False
    extra_config: dict | None = None
    description: str | None = None
    group: str | None = None
    tags: list[str] | None = None
    max_concurrency: int = 0
    timeout_seconds: int = 30
    error_rate_threshold: float = 0.5
    cooldown_seconds: int = 300
    model_catalog_enabled: bool | None = None
    auto_sync_enabled: bool = False
    sync_interval_seconds: int = 3600
    sync_remove_stale: bool = False
    pricing_sync_enabled: bool = False
    models: list["ChannelModelCreate"] = []

class ChannelModelCreate(BaseModel):
    model_name: str
    upstream_model: str
    public_model_key: str | None = None
    pricing_mode: str = "token"
    input_price: float = 0.0
    output_price: float = 0.0
    cache_creation_price: float = 0.0
    cache_read_price: float = 0.0
    price_per_request: float = 0.0
    price_per_second: float = 0.0
    price_source: str | None = None
    fallback_priority: int = 0
    endpoint_type: str | None = None
    protocol_profile: str | None = None
    test_payload: dict | None = None
    fixed_parameters: dict | None = None
    allowed_parameters: dict | None = None

class ChannelUpdate(BaseModel):
    name: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    priority: int | None = None
    weight: int | None = None
    is_active: bool | None = None
    status: str | None = None
    rate_limit: int | None = None
    daily_limit: int | None = None
    max_failures: int | None = None
    balance: float | None = None
    balance_account_type: str | None = None
    balance_monitoring_mode: str | None = None
    balance_unit: str | None = None
    balance_sync_interval_seconds: int | None = None
    reported_balance: float | None = None
    reported_balance_currency: str | None = None
    reported_balance_source: str | None = None
    low_balance_threshold: float | None = None
    critical_balance_threshold: float | None = None
    balance_check_enabled: bool | None = None
    auto_disable_on_exhausted: bool | None = None
    extra_config: dict | None = None
    description: str | None = None
    group: str | None = None
    tags: list[str] | None = None
    max_concurrency: int | None = None
    timeout_seconds: int | None = None
    error_rate_threshold: float | None = None
    cooldown_seconds: int | None = None
    model_catalog_enabled: bool | None = None
    auto_sync_enabled: bool | None = None
    sync_interval_seconds: int | None = None
    sync_remove_stale: bool | None = None
    pricing_sync_enabled: bool | None = None

class ChannelModelResponse(BaseModel):
    id: str
    channel_id: str
    model_name: str
    upstream_model: str
    public_model_key: str | None = None
    input_price: float
    output_price: float
    cache_creation_price: float = 0.0
    cache_read_price: float = 0.0
    pricing_mode: str = "token"
    price_per_request: float = 0.0
    price_per_second: float = 0.0
    fallback_priority: int = 0
    is_active: bool
    price_source: str | None = None
    endpoint_type: str | None = None
    protocol_profile: str | None = None
    test_payload: dict | None = None
    fixed_parameters: dict | None = None
    allowed_parameters: dict | None = None
    availability_tracking: bool = False
    availability_status: str = "manual"
    last_seen_at: datetime | None = None
    missing_since: datetime | None = None
    missing_sync_count: int = 0
    availability_reason: str | None = None

    model_config = {"from_attributes": True}

class ChannelResponse(BaseModel):
    id: str
    name: str
    provider: str
    base_url: str
    priority: int
    weight: int
    is_active: bool
    status: str
    consecutive_failures: int
    max_failures: int
    rate_limit: int
    daily_limit: int
    balance: float | None
    balance_account_type: str = "third_party"
    balance_monitoring_mode: str = "disabled"
    balance_unit: str | None = None
    balance_sync_interval_seconds: int = 1800
    balance_last_sync_attempt_at: datetime | None = None
    balance_sync_error: str | None = None
    balance_breakdown: dict[str, float] | None = None
    balance_api_sync_supported: bool = False
    dmx_balance_credentials_configured: bool = False
    reported_balance: float | None = None
    reported_balance_currency: str | None = None
    reported_balance_updated_at: datetime | None = None
    reported_balance_source: str | None = None
    estimated_balance: float | None = None
    estimated_balance_updated_at: datetime | None = None
    balance_freshness_status: str | None = None
    balance_status: str | None = None
    low_balance_threshold: float | None = None
    critical_balance_threshold: float | None = None
    balance_check_enabled: bool = False
    auto_disable_on_exhausted: bool = False
    today_cost: float = 0.0
    seven_day_cost: float = 0.0
    description: str | None
    group: str | None = None
    tags: list | None = None
    max_concurrency: int = 0
    timeout_seconds: int = 30
    error_rate_threshold: float = 0.5
    cooldown_seconds: int = 300
    model_catalog_enabled: bool = True
    auto_sync_enabled: bool = False
    sync_interval_seconds: int = 3600
    last_synced_at: datetime | None = None
    sync_status: str | None = None
    sync_remove_stale: bool = False
    pricing_sync_enabled: bool = False
    last_pricing_synced_at: datetime | None = None
    pricing_sync_status: str | None = None
    created_at: datetime
    models: list[ChannelModelResponse] = []

    model_config = {"from_attributes": True}


# ============ Model Alias ============

class ModelAliasCreate(BaseModel):
    alias: str = Field(max_length=100)
    target_model: str = Field(max_length=100)
    is_active: bool = True

class ModelAliasUpdate(BaseModel):
    alias: str | None = None
    target_model: str | None = None
    is_active: bool | None = None

class ModelAliasResponse(BaseModel):
    id: str
    alias: str
    target_model: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ============ Usage ============

class UsageResponse(BaseModel):
    id: str
    request_id: str
    model: str
    upstream_model: str | None = None
    actual_channel_name: str | None = None
    request_type: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost: float
    charge: float
    status: str
    latency_ms: int
    is_stream: bool
    error_message: str | None = None
    request_body: str | None = None
    response_body: str | None = None
    ttft_ms: int | None = None
    created_at: datetime
    username: str | None = None
    key_name: str | None = None
    charge_source: str | None = None
    failure_stage: str | None = None
    refund_status: str | None = None
    refund_amount: float | None = None
    result_summary: str | None = None
    billing_unit: str | None = None
    pricing_mode_snapshot: str | None = None
    cache_creation_tokens: int = 0
    cache_read_tokens: int = 0
    billed_requests: int = 0
    billed_seconds: int = 0

    model_config = {"from_attributes": True}

class UsageSummary(BaseModel):
    total_requests: int
    total_tokens: int
    success_count: int = 0
    failed_count: int = 0
    running_count: int = 0
    success_rate: float = 0
    avg_latency_ms: float = 0
    total_cost: float
    total_charge: float
    avg_ttft_ms: float | None = 0
    period: str


# ============ Payment ============

class RechargeRequest(BaseModel):
    amount: float = Field(gt=0)
    payment_method: str = Field(pattern="^(alipay)$")
    accepted_billing_terms: bool = False
    legal_versions: dict[str, str] = Field(default_factory=dict)

class ManualRechargeRequest(BaseModel):
    org_id: str | None = None
    user_id: str | None = None
    amount: float = Field(gt=0)
    remark: str | None = None
