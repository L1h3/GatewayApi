import csv
import io
import mimetypes
import os
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, delete, false, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import now_shanghai
from app.core.auth import get_current_user, require_super_admin
from app.core.distribution_access import (
    DISTRIBUTION_ROLE_CHANNEL_ADMIN,
    DISTRIBUTION_ROLE_OPTIONS,
    DISTRIBUTION_ROLE_SOURCE_TYPE,
    ROLE_REQUIRED_SOURCE_TYPE,
    VALID_DISTRIBUTION_ROLE_CODES,
    DistributionAccessContext,
    build_distribution_access_context,
    distribution_role_label,
)
from app.core.distribution import (
    ACTIVE,
    SOURCE_TYPE_PARTNER,
    SOURCE_TYPE_SALES,
    generate_partner_settlement,
    generate_ref_code,
    manual_delete_user_attribution,
    manual_set_user_attribution,
    period_bounds,
    resolve_active_ref_code,
)
from app.database import get_db
from app.models.config import AuditLog
from app.models.distribution import (
    DistributionCode,
    DistributionRevenueEvent,
    DistributionSettlement,
    DistributionSettlementAttachment,
    DistributionSettlementLine,
    DistributionSource,
    DistributionUserRole,
    UserAttribution,
    UserAttributionHistory,
    UserNonCommissionableCredit,
)
from app.models.published_model import PublishedModel
from app.models.subscription import SubscriptionOrder, SubscriptionPlan
from app.models.usage import UsageLog
from app.models.user import User

router = APIRouter(prefix="/distribution", tags=["分销管理"])

PAYOUT_RECIPIENT_TYPES = {"company", "individual", "other"}
PAYOUT_ACCOUNT_TYPES = {"bank", "alipay", "wechat", "other"}
PAYOUT_IDENTITY_TYPES = {"id_card", "passport", "other"}
PAYMENT_METHODS = {"bank_transfer", "alipay", "wechat", "other"}
INVOICE_STATUSES = {"not_required", "pending", "received", "exception"}
TAX_POLICIES = {"invoice_company", "individual_labor", "manual"}
TAX_STATUSES = {"not_required", "pending", "confirmed"}
ATTACHMENT_TYPES = {"payment_voucher", "invoice", "other"}
ALLOWED_ATTACHMENT_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_ATTACHMENT_SIZE = 10 * 1024 * 1024
MINIMUM_PAYOUT_AMOUNT = 100.0
ATTACHMENT_ROOT = Path(__file__).resolve().parents[3] / "storage" / "distribution-settlements"


class DistributionSourceCreate(BaseModel):
    type: str = Field(pattern="^(sales_rep|partner_channel)$")
    name: str = Field(min_length=1, max_length=100)
    owner_user_id: str
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    commission_rate: float | None = Field(default=None, ge=0, le=1)
    payout_recipient_type: str | None = Field(default=None, pattern="^(company|individual|other)$")
    payout_recipient_name: str | None = Field(default=None, max_length=120)
    payout_account_type: str | None = Field(default=None, pattern="^(bank|alipay|wechat|other)$")
    payout_bank_name: str | None = Field(default=None, max_length=120)
    payout_account_no: str | None = Field(default=None, max_length=120)
    payout_tax_id: str | None = Field(default=None, max_length=100)
    payout_identity_type: str | None = Field(default=None, pattern="^(id_card|passport|other)$")
    payout_identity_no: str | None = Field(default=None, max_length=120)
    payout_identity_verified: bool = False
    invoice_required: bool = False
    payout_note: str | None = None
    status: str = Field(default="active", pattern="^(active|inactive)$")
    remark: str | None = None

    @field_validator("commission_rate")
    @classmethod
    def validate_commission_rate(cls, value: float | None, info):
        return None

    @field_validator(
        "contact_name",
        "contact_phone",
        "contact_email",
        "payout_recipient_type",
        "payout_recipient_name",
        "payout_account_type",
        "payout_bank_name",
        "payout_account_no",
        "payout_tax_id",
        "payout_identity_type",
        "payout_identity_no",
        "payout_note",
        "remark",
        mode="before",
    )
    @classmethod
    def empty_string_to_none(cls, value: str | None):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class DistributionSourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    owner_user_id: str | None = None
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    commission_rate: float | None = Field(default=None, ge=0, le=1)
    payout_recipient_type: str | None = Field(default=None, pattern="^(company|individual|other)$")
    payout_recipient_name: str | None = Field(default=None, max_length=120)
    payout_account_type: str | None = Field(default=None, pattern="^(bank|alipay|wechat|other)$")
    payout_bank_name: str | None = Field(default=None, max_length=120)
    payout_account_no: str | None = Field(default=None, max_length=120)
    payout_tax_id: str | None = Field(default=None, max_length=100)
    payout_identity_type: str | None = Field(default=None, pattern="^(id_card|passport|other)$")
    payout_identity_no: str | None = Field(default=None, max_length=120)
    payout_identity_verified: bool | None = None
    invoice_required: bool | None = None
    payout_note: str | None = None
    status: str | None = Field(default=None, pattern="^(active|inactive)$")
    remark: str | None = None

    @field_validator(
        "contact_name",
        "contact_phone",
        "contact_email",
        "payout_recipient_type",
        "payout_recipient_name",
        "payout_account_type",
        "payout_bank_name",
        "payout_account_no",
        "payout_tax_id",
        "payout_identity_type",
        "payout_identity_no",
        "payout_note",
        "remark",
        mode="before",
    )
    @classmethod
    def empty_string_to_none(cls, value: str | None):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class AttributionBindRequest(BaseModel):
    user_id: str
    source_id: str
    code_id: str | None = None
    reason: str = Field(min_length=1, max_length=500)


class SettlementGenerateRequest(BaseModel):
    source_id: str
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    remark: str | None = None


class SettlementPaidRequest(BaseModel):
    remark: str | None = None
    tax_withholding_amount: float = Field(default=0.0, ge=0)
    actual_paid_amount: float | None = Field(default=None, ge=0)
    payment_method: str = Field(default="bank_transfer", pattern="^(bank_transfer|alipay|wechat|other)$")
    payment_reference_no: str = Field(min_length=1, max_length=120)
    payment_remark: str | None = None
    invoice_status: str | None = Field(default=None, pattern="^(not_required|pending|received|exception)$")
    invoice_no: str | None = Field(default=None, max_length=120)
    invoice_remark: str | None = None
    tax_status: str | None = Field(default=None, pattern="^(not_required|pending|confirmed)$")
    tax_policy: str | None = Field(default=None, pattern="^(invoice_company|individual_labor|manual)$")


class DistributionRoleAssignmentCreate(BaseModel):
    user_id: str
    role_code: str
    source_id: str | None = None
    status: str = Field(default="active", pattern="^(active|inactive)$")


class DistributionRoleAssignmentUpdate(BaseModel):
    status: str = Field(pattern="^(active|inactive)$")


async def require_distribution_access(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DistributionAccessContext:
    access = await build_distribution_access_context(db, user)
    if not access.can_access_distribution:
        raise HTTPException(status_code=403, detail="当前账号没有分销管理权限")
    return access


async def _access_or_unrestricted_for_direct_call(
    db: AsyncSession,
    value: DistributionAccessContext | User | None,
) -> DistributionAccessContext:
    """Keep direct unit-test calls concise while FastAPI still uses the dependency."""

    if isinstance(value, DistributionAccessContext):
        return value
    if value is None:
        return DistributionAccessContext.unrestricted()
    if isinstance(value, User):
        return DistributionAccessContext.unrestricted(value)
    return DistributionAccessContext.unrestricted()


def _source_visibility_condition(access: DistributionAccessContext, source_type: str | None = None):
    if access.is_super_admin:
        return DistributionSource.type == source_type if source_type else true()

    conditions = []
    if source_type in (None, SOURCE_TYPE_PARTNER):
        if access.can_view_all_partner_sources:
            conditions.append(DistributionSource.type == SOURCE_TYPE_PARTNER)
        elif access.partner_source_ids:
            conditions.append(DistributionSource.id.in_(access.partner_source_ids))
    if source_type in (None, SOURCE_TYPE_SALES) and access.sales_source_ids:
        conditions.append(DistributionSource.id.in_(access.sales_source_ids))
    return or_(*conditions) if conditions else false()


def _event_source_scope_condition(
    access: DistributionAccessContext,
    source_type: str,
    requested_source_id: str | None = None,
):
    allowed_ids = access.allowed_source_ids(source_type)
    if allowed_ids is None:
        return DistributionRevenueEvent.source_id == requested_source_id if requested_source_id else true()
    if requested_source_id:
        return DistributionRevenueEvent.source_id == requested_source_id if requested_source_id in allowed_ids else false()
    return DistributionRevenueEvent.source_id.in_(allowed_ids) if allowed_ids else false()


def _can_view_report_type(access: DistributionAccessContext, source_type: str) -> bool:
    if source_type == SOURCE_TYPE_SALES:
        return access.can_view_sales
    if source_type == SOURCE_TYPE_PARTNER:
        return access.can_view_partner
    return False


def _base_url(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}".rstrip("/")


def _clean_str(value: str | None) -> str | None:
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def _mask_secret(value: str | None, *, prefix: int = 4, suffix: int = 4) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) <= prefix + suffix:
        return "*" * len(text)
    return f"{text[:prefix]}{'*' * max(4, len(text) - prefix - suffix)}{text[-suffix:]}"


def _validate_source_payout_payload(payload: dict) -> None:
    recipient_type = payload.get("payout_recipient_type")
    account_type = payload.get("payout_account_type")
    identity_type = payload.get("payout_identity_type")
    if recipient_type and recipient_type not in PAYOUT_RECIPIENT_TYPES:
        raise HTTPException(status_code=400, detail="不支持的收款主体类型")
    if account_type and account_type not in PAYOUT_ACCOUNT_TYPES:
        raise HTTPException(status_code=400, detail="不支持的收款方式")
    if identity_type and identity_type not in PAYOUT_IDENTITY_TYPES:
        raise HTTPException(status_code=400, detail="不支持的证件类型")
    if payload.get("payout_account_no") and not (payload.get("payout_recipient_name") and account_type):
        raise HTTPException(status_code=400, detail="填写收款账号时必须填写收款主体和收款方式")
    if recipient_type == "individual":
        if not payload.get("payout_identity_type") or not payload.get("payout_identity_no"):
            raise HTTPException(status_code=400, detail="个人渠道必须填写完整实名证件信息")


def _apply_source_payout_fields(source: DistributionSource, payload: dict) -> None:
    payout_fields = (
        "payout_recipient_type",
        "payout_recipient_name",
        "payout_account_type",
        "payout_bank_name",
        "payout_account_no",
        "payout_tax_id",
        "payout_identity_type",
        "payout_identity_no",
        "payout_note",
    )
    for field in payout_fields:
        if field in payload:
            setattr(source, field, _clean_str(payload[field]))
    for field in ("payout_identity_verified", "invoice_required"):
        if field in payload and payload[field] is not None:
            setattr(source, field, bool(payload[field]))


def _source_payout_dict(source: DistributionSource, *, show_sensitive: bool) -> dict:
    account_no = source.payout_account_no or ""
    identity_no = source.payout_identity_no or ""
    return {
        "payout_recipient_type": source.payout_recipient_type,
        "payout_recipient_name": source.payout_recipient_name,
        "payout_account_type": source.payout_account_type,
        "payout_bank_name": source.payout_bank_name,
        "payout_account_no": account_no if show_sensitive else None,
        "payout_account_no_masked": _mask_secret(account_no),
        "payout_tax_id": source.payout_tax_id,
        "payout_identity_type": source.payout_identity_type,
        "payout_identity_no": identity_no if show_sensitive else None,
        "payout_identity_no_masked": _mask_secret(identity_no),
        "payout_identity_verified": bool(source.payout_identity_verified),
        "invoice_required": bool(source.invoice_required),
        "payout_note": source.payout_note,
    }


def _attachment_dict(attachment: DistributionSettlementAttachment) -> dict:
    return {
        "id": attachment.id,
        "settlement_id": attachment.settlement_id,
        "attachment_type": attachment.attachment_type,
        "file_name": attachment.file_name,
        "content_type": attachment.content_type,
        "file_size": int(attachment.file_size or 0),
        "uploaded_by": attachment.uploaded_by,
        "uploaded_at": attachment.uploaded_at,
        "remark": attachment.remark,
    }


def _referral_link(request: Request, code: DistributionCode | None) -> str:
    if not code:
        return ""
    landing_path = code.landing_path or "/#/login?mode=register"
    if landing_path.startswith("http://") or landing_path.startswith("https://"):
        base = landing_path
    else:
        base = f"{_base_url(request)}{landing_path if landing_path.startswith('/') else '/' + landing_path}"
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}ref={quote(code.ref_code)}"


def _source_delete_block_reason(blockers: list[dict]) -> str:
    if not blockers:
        return ""
    summary = "、".join(f"{item['count']} 个{item['label']}" for item in blockers)
    actions = "；".join(item["action"] for item in blockers if item.get("action"))
    if actions:
        return f"该推广来源暂不能删除：已有 {summary}。处理方式：{actions}。处理完成后再删除，或仅停止新使用时直接停用来源。"
    return f"该推广来源暂不能删除：已有 {summary}。处理完成后再删除，或仅停止新使用时直接停用来源。"


def _source_delete_dependency_checks(source_id: str) -> list[dict]:
    return [
        {
            "key": "current_attributions",
            "label": "当前归因用户",
            "query": select(func.count(UserAttribution.user_id)).where(UserAttribution.current_source_id == source_id),
            "target_tab": "attributions",
            "action": "到「用户归因」页筛选该来源，删除或改绑这些当前归因",
        },
        {
            "key": "revenue_events",
            "label": "收入事件",
            "query": select(func.count(DistributionRevenueEvent.id)).where(DistributionRevenueEvent.source_id == source_id),
            "target_tab": "sales_or_partner",
            "action": "到「销售绩效」或「渠道分成」页筛选该来源，确认并处理关联收入事件",
        },
        {
            "key": "settlements",
            "label": "结算单",
            "query": select(func.count(DistributionSettlement.id)).where(DistributionSettlement.source_id == source_id),
            "target_tab": "settlements",
            "action": "到「渠道结算单」页筛选该来源，作废或处理关联结算单",
        },
    ]


async def _source_delete_blockers(db: AsyncSession, source_id: str) -> list[dict]:
    blockers = []
    for check in _source_delete_dependency_checks(source_id):
        count = await db.scalar(check["query"]) or 0
        if count:
            blockers.append(
                {
                    "key": check["key"],
                    "label": check["label"],
                    "count": int(count),
                    "target_tab": check["target_tab"],
                    "action": check["action"],
                }
            )
    return blockers


async def _source_delete_cleanups(db: AsyncSession, source_id: str) -> list[dict]:
    history_count = await db.scalar(
        select(func.count(UserAttributionHistory.id)).where(
            or_(
                UserAttributionHistory.old_source_id == source_id,
                UserAttributionHistory.new_source_id == source_id,
            )
        )
    ) or 0
    if not history_count:
        return []
    return [
        {
            "key": "attribution_history",
            "label": "归因历史",
            "count": int(history_count),
            "action": "删除来源时自动清理，不会作为删除阻塞",
        }
    ]


def _source_delete_block_detail(source_id: str, blockers: list[dict]) -> dict:
    return {
        "code": "distribution_source_delete_blocked",
        "source_id": source_id,
        "message": _source_delete_block_reason(blockers),
        "blockers": blockers,
    }


def _source_dict(
    source: DistributionSource,
    code: DistributionCode | None,
    request: Request,
    bound_count: int = 0,
    delete_blockers: list[dict] | None = None,
    delete_cleanups: list[dict] | None = None,
    owner: User | None = None,
    show_sensitive: bool = True,
) -> dict:
    blockers = delete_blockers or []
    cleanups = delete_cleanups or []
    data = {
        "id": source.id,
        "type": source.type,
        "name": source.name,
        "contact_name": source.contact_name,
        "contact_phone": source.contact_phone,
        "contact_email": source.contact_email,
        "owner_user_id": source.owner_user_id,
        "owner_username": owner.username if owner else None,
        "owner_email": owner.email if owner else None,
        "commission_rate": None,
        "status": source.status,
        "remark": source.remark,
        "created_by": source.created_by,
        "created_at": source.created_at,
        "updated_at": source.updated_at,
        "code": _code_dict(code, request) if code else None,
        "bound_user_count": bound_count,
        "can_delete": not blockers,
        "delete_blockers": blockers,
        "delete_cleanups": cleanups,
        "delete_block_reason": _source_delete_block_reason(blockers),
    }
    data.update(_source_payout_dict(source, show_sensitive=show_sensitive))
    return data


def _code_dict(code: DistributionCode | None, request: Request | None = None) -> dict | None:
    if not code:
        return None
    return {
        "id": code.id,
        "source_id": code.source_id,
        "ref_code": code.ref_code,
        "status": code.status,
        "landing_path": code.landing_path,
        "referral_link": _referral_link(request, code) if request else "",
        "created_by": code.created_by,
        "created_at": code.created_at,
        "last_used_at": code.last_used_at,
    }


def _role_assignment_dict(role: DistributionUserRole, user: User | None, source: DistributionSource | None) -> dict:
    return {
        "id": role.id,
        "user_id": role.user_id,
        "username": user.username if user else None,
        "email": user.email if user else None,
        "role_code": role.role_code,
        "role_name": distribution_role_label(role.role_code),
        "source_id": role.source_id,
        "source_type": role.source_type or (source.type if source else None),
        "source_name": source.name if source else None,
        "status": role.status,
        "created_by": role.created_by,
        "created_at": role.created_at,
        "updated_at": role.updated_at,
    }


async def _validate_role_assignment_payload(
    db: AsyncSession,
    *,
    user_id: str,
    role_code: str,
    source_id: str | None,
) -> tuple[User, DistributionSource | None, str | None]:
    if role_code not in VALID_DISTRIBUTION_ROLE_CODES:
        raise HTTPException(status_code=400, detail="不支持的分销角色")

    user = await db.scalar(select(User).where(User.id == user_id, User.group != "deleted"))
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="不能给已停用用户分配分销角色")

    if role_code == DISTRIBUTION_ROLE_CHANNEL_ADMIN:
        if source_id:
            raise HTTPException(status_code=400, detail="渠道管理员管理所有外部渠道，不需要绑定单个渠道")
        return user, None, None

    required_source_type = ROLE_REQUIRED_SOURCE_TYPE.get(role_code)
    if not source_id or not required_source_type:
        raise HTTPException(status_code=400, detail="该分销角色必须绑定推广来源")
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")
    if source.type != required_source_type:
        expected = "外部渠道" if required_source_type == SOURCE_TYPE_PARTNER else "内部销售"
        raise HTTPException(status_code=400, detail=f"{distribution_role_label(role_code)}必须绑定{expected}来源")
    return user, source, source.type


async def _validate_source_owner(db: AsyncSession, owner_user_id: str | None, source_type: str) -> User:
    if not owner_user_id:
        raise HTTPException(status_code=400, detail="请选择负责人账号")
    expected_role = DISTRIBUTION_ROLE_SOURCE_TYPE.get(source_type)
    if not expected_role:
        raise HTTPException(status_code=400, detail="不支持的推广来源类型")
    owner = await db.scalar(select(User).where(User.id == owner_user_id, User.group != "deleted"))
    if not owner:
        raise HTTPException(status_code=404, detail="负责人用户不存在")
    if not owner.is_active:
        raise HTTPException(status_code=400, detail="负责人账号已停用")
    if owner.distribution_role != expected_role:
        expected = distribution_role_label(expected_role)
        raise HTTPException(status_code=400, detail=f"请选择分销身份为“{expected}”的用户作为负责人")
    return owner


async def _sync_source_owner_role(
    db: AsyncSession,
    *,
    source: DistributionSource,
    owner: User,
    operator: str | None,
) -> DistributionUserRole:
    role_code = DISTRIBUTION_ROLE_SOURCE_TYPE[source.type]
    await db.execute(delete(DistributionUserRole).where(DistributionUserRole.source_id == source.id))
    role = DistributionUserRole(
        id=str(uuid.uuid4()),
        user_id=owner.id,
        role_code=role_code,
        source_id=source.id,
        source_type=source.type,
        status="active",
        created_by=operator,
        created_at=now_shanghai(),
        updated_at=now_shanghai(),
    )
    source.owner_user_id = owner.id
    db.add(role)
    return role


async def _source_owner_map(db: AsyncSession, sources: list[DistributionSource]) -> dict[str, User]:
    owner_ids = {source.owner_user_id for source in sources if source.owner_user_id}
    if not owner_ids:
        return {}
    users = (await db.execute(select(User).where(User.id.in_(owner_ids)))).scalars().all()
    return {user.id: user for user in users}


def _event_dict(
    event: DistributionRevenueEvent,
    source_name: str | None,
    username: str | None,
    email: str | None,
    non_commissionable_credit_remaining: float = 0.0,
    event_detail: dict | None = None,
    non_commissionable_credit_remaining_after: float | None = None,
) -> dict:
    model_commission_configured = True
    if event.source_type_snapshot == SOURCE_TYPE_PARTNER and event.event_type == "api_usage":
        model_commission_configured = bool((event_detail or {}).get("model_commission_configured", event.model_commission_cap_rate_snapshot is not None))
    model_commission_cap_rate = (
        None
        if not model_commission_configured or event.model_commission_cap_rate_snapshot is None
        else float(event.model_commission_cap_rate_snapshot or 0.0)
    )
    runtime_margin_rate = None if event.runtime_margin_rate_snapshot is None else float(event.runtime_margin_rate_snapshot or 0.0)
    return {
        "id": event.id,
        "source_id": event.source_id,
        "source_name": source_name,
        "user_id": event.user_id,
        "username": username,
        "email": email,
        "event_type": event.event_type,
        "event_detail": event_detail or {},
        "business_table": event.business_table,
        "business_id": event.business_id,
        "reference_no": event.reference_no,
        "gross_amount": float(event.gross_amount or 0.0),
        "excluded_amount": float(event.excluded_amount or 0.0),
        "commissionable_amount": float(event.commissionable_amount or 0.0),
        "non_commissionable_credit_remaining": float(non_commissionable_credit_remaining or 0.0),
        "non_commissionable_credit_remaining_after": float(
            non_commissionable_credit_remaining if non_commissionable_credit_remaining_after is None else non_commissionable_credit_remaining_after
        ),
        "source_commission_rate": float(event.source_commission_rate_snapshot or event.commission_rate_snapshot or 0.0),
        "model_commission_cap_rate": model_commission_cap_rate,
        "model_commission_configured": model_commission_configured,
        "runtime_margin_rate": runtime_margin_rate,
        "commission_rate": float(event.commission_rate_snapshot or 0.0),
        "commission_amount": float(event.commission_amount_snapshot or 0.0),
        "occurred_at": event.occurred_at,
        "settlement_id": event.settlement_id,
        "status": event.status,
    }


async def _first_codes(db: AsyncSession, source_ids: list[str]) -> dict[str, DistributionCode]:
    if not source_ids:
        return {}
    result = await db.execute(
        select(DistributionCode)
        .where(DistributionCode.source_id.in_(source_ids))
        .order_by(DistributionCode.created_at.asc())
    )
    code_map = {}
    for code in result.scalars().all():
        code_map.setdefault(code.source_id, code)
    return code_map


async def _bound_counts(db: AsyncSession, source_ids: list[str]) -> dict[str, int]:
    if not source_ids:
        return {}
    result = await db.execute(
        select(UserAttribution.current_source_id, func.count(UserAttribution.user_id))
        .where(UserAttribution.current_source_id.in_(source_ids))
        .group_by(UserAttribution.current_source_id)
    )
    return {row[0]: int(row[1] or 0) for row in result.all()}


@router.get("/codes/{ref_code}/resolve")
async def resolve_ref_code_public(ref_code: str, db: AsyncSession = Depends(get_db)):
    resolved = await resolve_active_ref_code(db, ref_code)
    if not resolved:
        return {"valid": False}
    source, _ = resolved
    return {"valid": True, "source_type": source.type}


@router.get("/roles")
async def list_distribution_roles(_: User = Depends(require_super_admin)):
    return {"items": list(DISTRIBUTION_ROLE_OPTIONS)}


@router.get("/role-assignments")
async def list_role_assignments(
    q: str | None = Query(default=None),
    role_code: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(active|inactive)$"),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    query = (
        select(DistributionUserRole, User, DistributionSource)
        .join(User, User.id == DistributionUserRole.user_id)
        .outerjoin(DistributionSource, DistributionSource.id == DistributionUserRole.source_id)
        .where(User.group != "deleted")
        .order_by(DistributionUserRole.created_at.desc())
    )
    filters = []
    if q:
        keyword = f"%{q.strip()}%"
        filters.append(
            or_(
                User.username.ilike(keyword),
                User.email.ilike(keyword),
                DistributionSource.name.ilike(keyword),
            )
        )
    if role_code:
        filters.append(DistributionUserRole.role_code == role_code)
    if source_id:
        filters.append(DistributionUserRole.source_id == source_id)
    if status:
        filters.append(DistributionUserRole.status == status)
    if filters:
        query = query.where(and_(*filters))
    rows = (await db.execute(query)).all()
    return {"items": [_role_assignment_dict(role, user, source) for role, user, source in rows]}


@router.post("/role-assignments")
async def create_role_assignment(
    data: DistributionRoleAssignmentCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    user, source, source_type = await _validate_role_assignment_payload(
        db,
        user_id=data.user_id,
        role_code=data.role_code,
        source_id=data.source_id,
    )
    duplicate_filters = [
        DistributionUserRole.user_id == user.id,
        DistributionUserRole.role_code == data.role_code,
    ]
    if source:
        duplicate_filters.append(DistributionUserRole.source_id == source.id)
    else:
        duplicate_filters.append(DistributionUserRole.source_id.is_(None))
    duplicate = await db.scalar(select(DistributionUserRole).where(and_(*duplicate_filters)))
    if duplicate:
        raise HTTPException(status_code=400, detail="该用户已经拥有相同的分销角色绑定")

    role = DistributionUserRole(
        id=str(uuid.uuid4()),
        user_id=user.id,
        role_code=data.role_code,
        source_id=source.id if source else None,
        source_type=source_type,
        status=data.status,
        created_by=admin.username,
        created_at=now_shanghai(),
        updated_at=now_shanghai(),
    )
    db.add(role)
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="create_distribution_user_role",
            target_type="distribution_user_role",
            target_id=role.id,
            target_name=user.username,
            detail=f"给用户 {user.username} 分配分销角色 {distribution_role_label(role.role_code)}"
            + (f"，范围={source.name}" if source else "，范围=全部外部渠道"),
            ip=request.client.host if request.client else None,
        )
    )
    await db.flush()
    return _role_assignment_dict(role, user, source)


@router.put("/role-assignments/{assignment_id}")
async def update_role_assignment(
    assignment_id: str,
    data: DistributionRoleAssignmentUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    row = await db.execute(
        select(DistributionUserRole, User, DistributionSource)
        .join(User, User.id == DistributionUserRole.user_id)
        .outerjoin(DistributionSource, DistributionSource.id == DistributionUserRole.source_id)
        .where(DistributionUserRole.id == assignment_id)
    )
    found = row.first()
    if not found:
        raise HTTPException(status_code=404, detail="分销角色绑定不存在")
    role, user, source = found
    role.status = data.status
    role.updated_at = now_shanghai()
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="update_distribution_user_role",
            target_type="distribution_user_role",
            target_id=role.id,
            target_name=user.username,
            detail=f"更新分销角色 {distribution_role_label(role.role_code)} 状态为 {role.status}",
            ip=request.client.host if request.client else None,
        )
    )
    await db.flush()
    return _role_assignment_dict(role, user, source)


@router.delete("/role-assignments/{assignment_id}")
async def delete_role_assignment(
    assignment_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    row = await db.execute(
        select(DistributionUserRole, User, DistributionSource)
        .join(User, User.id == DistributionUserRole.user_id)
        .outerjoin(DistributionSource, DistributionSource.id == DistributionUserRole.source_id)
        .where(DistributionUserRole.id == assignment_id)
    )
    found = row.first()
    if not found:
        raise HTTPException(status_code=404, detail="分销角色绑定不存在")
    role, user, source = found
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="delete_distribution_user_role",
            target_type="distribution_user_role",
            target_id=role.id,
            target_name=user.username,
            detail=f"删除分销角色 {distribution_role_label(role.role_code)}"
            + (f"，范围={source.name}" if source else "，范围=全部外部渠道"),
            ip=request.client.host if request.client else None,
        )
    )
    await db.delete(role)
    return {"message": "已删除"}


@router.get("/sources")
async def list_sources(
    request: Request,
    q: str | None = Query(default=None),
    type: str | None = Query(default=None, pattern="^(sales_rep|partner_channel)$"),
    status: str | None = Query(default=None, pattern="^(active|inactive)$"),
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    query = select(DistributionSource).order_by(DistributionSource.created_at.desc())
    filters = [_source_visibility_condition(access, type)]
    if q:
        keyword = f"%{q.strip()}%"
        filters.append(
            or_(
                DistributionSource.name.ilike(keyword),
                DistributionSource.contact_name.ilike(keyword),
                DistributionSource.contact_phone.ilike(keyword),
                DistributionSource.contact_email.ilike(keyword),
            )
        )
    if type:
        filters.append(DistributionSource.type == type)
    if status:
        filters.append(DistributionSource.status == status)
    if filters:
        query = query.where(and_(*filters))

    sources = (await db.execute(query)).scalars().all()
    source_ids = [s.id for s in sources]
    code_map = await _first_codes(db, source_ids)
    count_map = await _bound_counts(db, source_ids)
    owner_map = await _source_owner_map(db, sources)
    items = []
    for source in sources:
        blockers = await _source_delete_blockers(db, source.id)
        cleanups = await _source_delete_cleanups(db, source.id)
        items.append(
            _source_dict(
                source,
                code_map.get(source.id),
                request,
                count_map.get(source.id, 0),
                blockers,
                cleanups,
                owner_map.get(source.owner_user_id),
                show_sensitive=access.is_super_admin,
            )
        )
    return items


@router.post("/sources")
async def create_source(
    data: DistributionSourceCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    owner = await _validate_source_owner(db, data.owner_user_id, data.type)
    payload = data.model_dump()
    _validate_source_payout_payload(payload)
    source = DistributionSource(
        id=str(uuid.uuid4()),
        type=data.type,
        name=data.name.strip(),
        owner_user_id=owner.id,
        contact_name=data.contact_name,
        contact_phone=data.contact_phone,
        contact_email=data.contact_email,
        payout_recipient_type=_clean_str(data.payout_recipient_type),
        payout_recipient_name=_clean_str(data.payout_recipient_name),
        payout_account_type=_clean_str(data.payout_account_type),
        payout_bank_name=_clean_str(data.payout_bank_name),
        payout_account_no=_clean_str(data.payout_account_no),
        payout_tax_id=_clean_str(data.payout_tax_id),
        payout_identity_type=_clean_str(data.payout_identity_type),
        payout_identity_no=_clean_str(data.payout_identity_no),
        payout_identity_verified=bool(data.payout_identity_verified),
        invoice_required=bool(data.invoice_required),
        payout_note=_clean_str(data.payout_note),
        commission_rate=None,
        status=data.status,
        remark=data.remark,
        created_by=admin.username,
    )
    db.add(source)
    await db.flush()
    await _sync_source_owner_role(db, source=source, owner=owner, operator=admin.username)
    code = DistributionCode(
        id=str(uuid.uuid4()),
        source_id=source.id,
        ref_code=await generate_ref_code(db, source.type),
        status="active",
        landing_path="/#/login?mode=register",
        created_by=admin.username,
    )
    db.add(code)
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="create_distribution_source",
            target_type="distribution_source",
            target_id=source.id,
            target_name=source.name,
            detail=f"创建推广来源 {source.name}，类型={source.type}，负责人={owner.username}，ref_code={code.ref_code}",
        )
    )
    await db.flush()
    return _source_dict(source, code, request, owner=owner, show_sensitive=True)


@router.get("/sources/{source_id}")
async def get_source(
    source_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    source = await db.scalar(
        select(DistributionSource).where(
            DistributionSource.id == source_id,
            _source_visibility_condition(access),
        )
    )
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")
    code = await db.scalar(
        select(DistributionCode)
        .where(DistributionCode.source_id == source_id)
        .order_by(DistributionCode.created_at.asc())
        .limit(1)
    )
    bound_count = await db.scalar(
        select(func.count(UserAttribution.user_id)).where(UserAttribution.current_source_id == source_id)
    ) or 0
    blockers = await _source_delete_blockers(db, source_id)
    cleanups = await _source_delete_cleanups(db, source_id)
    owner = await db.scalar(select(User).where(User.id == source.owner_user_id)) if source.owner_user_id else None
    return _source_dict(source, code, request, int(bound_count), blockers, cleanups, owner, show_sensitive=access.is_super_admin)


@router.put("/sources/{source_id}")
async def update_source(
    source_id: str,
    data: DistributionSourceUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")
    payload = data.model_dump(exclude_unset=True)
    owner = None
    if "owner_user_id" in payload:
        owner = await _validate_source_owner(db, payload["owner_user_id"], source.type)
    validation_payload = {
        "payout_recipient_type": source.payout_recipient_type,
        "payout_recipient_name": source.payout_recipient_name,
        "payout_account_type": source.payout_account_type,
        "payout_bank_name": source.payout_bank_name,
        "payout_account_no": source.payout_account_no,
        "payout_tax_id": source.payout_tax_id,
        "payout_identity_type": source.payout_identity_type,
        "payout_identity_no": source.payout_identity_no,
        "payout_identity_verified": source.payout_identity_verified,
        "invoice_required": source.invoice_required,
        "payout_note": source.payout_note,
    }
    validation_payload.update({k: v for k, v in payload.items() if k in validation_payload})
    _validate_source_payout_payload(validation_payload)
    for field in ("name", "contact_name", "contact_phone", "contact_email", "status", "remark"):
        if field in payload:
            setattr(source, field, payload[field])
    _apply_source_payout_fields(source, payload)
    if owner:
        await _sync_source_owner_role(db, source=source, owner=owner, operator=admin.username)
    if source.type == SOURCE_TYPE_PARTNER:
        source.commission_rate = None
    source.updated_at = now_shanghai()
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="update_distribution_source",
            target_type="distribution_source",
            target_id=source.id,
            target_name=source.name,
            detail="更新推广来源信息",
        )
    )
    await db.flush()
    code = await db.scalar(
        select(DistributionCode).where(DistributionCode.source_id == source_id).order_by(DistributionCode.created_at.asc()).limit(1)
    )
    bound_count = await db.scalar(select(func.count(UserAttribution.user_id)).where(UserAttribution.current_source_id == source_id)) or 0
    blockers = await _source_delete_blockers(db, source_id)
    cleanups = await _source_delete_cleanups(db, source_id)
    owner = owner or (await db.scalar(select(User).where(User.id == source.owner_user_id)) if source.owner_user_id else None)
    return _source_dict(source, code, request, int(bound_count), blockers, cleanups, owner, show_sensitive=True)


@router.delete("/sources/{source_id}")
async def delete_source(
    source_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")

    blockers = await _source_delete_blockers(db, source_id)
    if blockers:
        raise HTTPException(status_code=409, detail=_source_delete_block_detail(source_id, blockers))

    historical_first_attributions = (
        await db.execute(
            select(UserAttribution).where(
                UserAttribution.first_source_id == source_id,
                UserAttribution.current_source_id != source_id,
            )
        )
    ).scalars().all()
    for attribution in historical_first_attributions:
        attribution.first_source_id = attribution.current_source_id
        attribution.first_code_id = attribution.current_code_id

    await db.execute(
        delete(UserAttributionHistory).where(
            or_(
                UserAttributionHistory.old_source_id == source_id,
                UserAttributionHistory.new_source_id == source_id,
            )
        )
    )

    codes = (
        await db.execute(
            select(DistributionCode)
            .where(DistributionCode.source_id == source_id)
            .order_by(DistributionCode.created_at.asc())
        )
    ).scalars().all()
    for code in codes:
        await db.delete(code)

    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="delete_distribution_source",
            target_type="distribution_source",
            target_id=source.id,
            target_name=source.name,
            detail=f"删除推广来源 {source.name}",
        )
    )
    await db.delete(source)
    return {"message": "已删除"}


@router.post("/sources/{source_id}/disable")
async def disable_source(source_id: str, db: AsyncSession = Depends(get_db), admin: User = Depends(require_super_admin)):
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")
    source.status = "inactive"
    source.updated_at = now_shanghai()
    db.add(AuditLog(user_id=admin.id, username=admin.username, action="disable_distribution_source", target_type="distribution_source", target_id=source.id, target_name=source.name, detail="停用推广来源"))
    return {"message": "已停用"}


@router.post("/sources/{source_id}/enable")
async def enable_source(source_id: str, db: AsyncSession = Depends(get_db), admin: User = Depends(require_super_admin)):
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")
    source.status = ACTIVE
    source.updated_at = now_shanghai()
    db.add(AuditLog(user_id=admin.id, username=admin.username, action="enable_distribution_source", target_type="distribution_source", target_id=source.id, target_name=source.name, detail="启用推广来源"))
    return {"message": "已启用"}


@router.post("/sources/{source_id}/codes")
async def create_source_code(
    source_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == source_id))
    if not source:
        raise HTTPException(status_code=404, detail="推广来源不存在")
    code = DistributionCode(
        id=str(uuid.uuid4()),
        source_id=source.id,
        ref_code=await generate_ref_code(db, source.type),
        status=ACTIVE,
        landing_path="/#/login?mode=register",
        created_by=admin.username,
    )
    db.add(code)
    await db.flush()
    return _code_dict(code, request)


@router.post("/codes/{code_id}/disable")
async def disable_code(code_id: str, db: AsyncSession = Depends(get_db), _: User = Depends(require_super_admin)):
    code = await db.scalar(select(DistributionCode).where(DistributionCode.id == code_id))
    if not code:
        raise HTTPException(status_code=404, detail="推广码不存在")
    code.status = "inactive"
    return {"message": "已停用"}


@router.get("/attributions")
async def list_attributions(
    q: str | None = Query(default=None),
    source_id: str | None = Query(default=None),
    source_type: str | None = Query(default=None, pattern="^(sales_rep|partner_channel)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    query = (
        select(User, UserAttribution, DistributionSource, DistributionCode)
        .join(UserAttribution, UserAttribution.user_id == User.id)
        .join(DistributionSource, DistributionSource.id == UserAttribution.current_source_id)
        .outerjoin(DistributionCode, DistributionCode.id == UserAttribution.current_code_id)
        .where(User.group != "deleted", _source_visibility_condition(access, source_type))
    )
    filters = []
    if q:
        keyword = f"%{q.strip()}%"
        filters.append(
            or_(
                User.username.ilike(keyword),
                User.email.ilike(keyword),
                DistributionSource.name.ilike(keyword),
                DistributionCode.ref_code.ilike(keyword),
            )
        )
    if source_id:
        filters.append(UserAttribution.current_source_id == source_id)
    if source_type:
        filters.append(DistributionSource.type == source_type)
    if filters:
        query = query.where(and_(*filters))
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0
    rows = (
        await db.execute(
            query.order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = []
    for user, attr, source, code in rows:
        items.append(
            {
                "user_id": user.id,
                "username": user.username,
                "email": user.email,
                "current_source_id": attr.current_source_id if attr else None,
                "current_source_type": source.type if source else None,
                "current_source_name": source.name if source else None,
                "current_ref_code": code.ref_code if code else None,
                "first_source_id": attr.first_source_id if attr else None,
                "bound_at": attr.bound_at if attr else None,
                "current_effective_from": attr.current_effective_from if attr else None,
                "updated_by": attr.updated_by if attr else None,
                "updated_at": attr.updated_at if attr else None,
                "remark": attr.remark if attr else None,
            }
        )
    return {"items": items, "total": int(total), "page": page, "page_size": page_size}


@router.post("/attributions/bind")
async def bind_attribution(
    data: AttributionBindRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    user = await db.scalar(select(User).where(User.id == data.user_id))
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    existing = await db.scalar(select(UserAttribution).where(UserAttribution.user_id == data.user_id))
    if existing:
        raise HTTPException(status_code=400, detail="用户已有归因，请使用改绑")
    try:
        attr = await manual_set_user_attribution(
            db, user_id=data.user_id, source_id=data.source_id, code_id=data.code_id, operator=admin.username, reason=data.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="bind_user_attribution",
            target_type="user",
            target_id=user.id,
            target_name=user.username,
            detail=f"补绑用户归因，原因：{data.reason}",
            ip=request.client.host if request.client else None,
        )
    )
    return {"message": "绑定成功", "attribution_id": attr.id}


@router.post("/attributions/rebind")
async def rebind_attribution(
    data: AttributionBindRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    user = await db.scalar(select(User).where(User.id == data.user_id))
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    try:
        attr = await manual_set_user_attribution(
            db, user_id=data.user_id, source_id=data.source_id, code_id=data.code_id, operator=admin.username, reason=data.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="rebind_user_attribution",
            target_type="user",
            target_id=user.id,
            target_name=user.username,
            detail=f"改绑用户归因，原因：{data.reason}",
            ip=request.client.host if request.client else None,
        )
    )
    return {"message": "改绑成功", "attribution_id": attr.id}


@router.delete("/attributions/{user_id}")
async def delete_attribution(
    user_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    user = await db.scalar(select(User).where(User.id == user_id))
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    try:
        await manual_delete_user_attribution(
            db,
            user_id=user_id,
            operator=admin.username,
            reason="管理员删除当前归因",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="delete_user_attribution",
            target_type="user",
            target_id=user.id,
            target_name=user.username,
            detail="删除用户当前归因",
            ip=request.client.host if request.client else None,
        )
    )
    return {"message": "归因已删除"}


@router.get("/attributions/{user_id}/history")
async def attribution_history(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not access.is_super_admin:
        allowed = await db.scalar(
            select(func.count(UserAttribution.user_id))
            .join(DistributionSource, DistributionSource.id == UserAttribution.current_source_id)
            .where(
                UserAttribution.user_id == user_id,
                _source_visibility_condition(access),
            )
        )
        if not allowed:
            raise HTTPException(status_code=403, detail="无权查看该用户归因历史")
    rows = (
        await db.execute(
            select(UserAttributionHistory)
            .where(UserAttributionHistory.user_id == user_id)
            .order_by(UserAttributionHistory.created_at.desc())
        )
    ).scalars().all()
    source_ids = list({x for h in rows for x in (h.old_source_id, h.new_source_id) if x})
    code_ids = list({x for h in rows for x in (h.old_code_id, h.new_code_id) if x})
    source_map = {}
    code_map = {}
    if source_ids:
        source_map = {s.id: s for s in (await db.execute(select(DistributionSource).where(DistributionSource.id.in_(source_ids)))).scalars().all()}
    if code_ids:
        code_map = {c.id: c for c in (await db.execute(select(DistributionCode).where(DistributionCode.id.in_(code_ids)))).scalars().all()}
    items = []
    for h in rows:
        is_unbind = h.change_type == "manual_unbind"
        items.append(
            {
                "id": h.id,
                "user_id": h.user_id,
                "old_source_id": h.old_source_id,
                "old_source_name": source_map[h.old_source_id].name if h.old_source_id in source_map else None,
                "old_ref_code": code_map[h.old_code_id].ref_code if h.old_code_id in code_map else None,
                "new_source_id": None if is_unbind else h.new_source_id,
                "new_source_name": None if is_unbind else source_map[h.new_source_id].name if h.new_source_id in source_map else None,
                "new_ref_code": None if is_unbind else code_map[h.new_code_id].ref_code if h.new_code_id in code_map else None,
                "change_type": h.change_type,
                "effective_from": h.effective_from,
                "operator": h.operator,
                "reason": h.reason,
                "created_at": h.created_at,
            }
        )
    return items


def _date_filters(start_date: str | None, end_date: str | None) -> list:
    filters = []
    if start_date:
        filters.append(DistributionRevenueEvent.occurred_at >= datetime.strptime(start_date, "%Y-%m-%d"))
    if end_date:
        end = datetime.strptime(end_date, "%Y-%m-%d")
        filters.append(DistributionRevenueEvent.occurred_at < end.replace(hour=23, minute=59, second=59, microsecond=999999))
    return filters


async def _report_rows(
    db: AsyncSession,
    *,
    access: DistributionAccessContext,
    source_type: str,
    start_date: str | None,
    end_date: str | None,
    source_id: str | None,
    user_id: str | None,
    user_q: str | None = None,
    event_type: str | None = None,
) -> list:
    filters = [
        DistributionRevenueEvent.source_type_snapshot == source_type,
        DistributionRevenueEvent.status == ACTIVE,
        _event_source_scope_condition(access, source_type, source_id),
    ]
    filters.extend(_date_filters(start_date, end_date))
    if user_id:
        filters.append(DistributionRevenueEvent.user_id == user_id)
    user_keyword = (user_q or "").strip()
    if user_keyword:
        pattern = f"%{user_keyword}%"
        filters.append(or_(User.username.ilike(pattern), User.email.ilike(pattern), User.id.ilike(pattern)))
    if event_type:
        filters.append(DistributionRevenueEvent.event_type == event_type)
    result = await db.execute(
        select(DistributionRevenueEvent, DistributionSource.name, User.username, User.email)
        .join(DistributionSource, DistributionSource.id == DistributionRevenueEvent.source_id)
        .join(User, User.id == DistributionRevenueEvent.user_id)
        .where(and_(*filters))
        .order_by(DistributionRevenueEvent.occurred_at.desc())
    )
    return result.all()


async def _event_detail_map(db: AsyncSession, events: list[DistributionRevenueEvent]) -> dict[tuple[str, str], dict]:
    details: dict[tuple[str, str], dict] = {}
    usage_ids = [event.business_id for event in events if event.business_table == "usage_logs" and event.business_id]
    if usage_ids:
        result = await db.execute(
            select(UsageLog.id, UsageLog.model, UsageLog.request_type, PublishedModel.distribution_commission_cap_rate)
            .outerjoin(PublishedModel, PublishedModel.model_id == UsageLog.model)
            .where(UsageLog.id.in_(list(set(usage_ids))))
        )
        for usage_id, model, request_type, model_commission_cap_rate in result.all():
            details[("usage_logs", usage_id)] = {
                "model_name": model,
                "request_type": request_type,
                "model_commission_configured": model_commission_cap_rate is not None,
            }

    order_ids = [event.business_id for event in events if event.business_table == "subscription_orders" and event.business_id]
    if order_ids:
        result = await db.execute(
            select(SubscriptionOrder.id, SubscriptionPlan.name)
            .outerjoin(SubscriptionPlan, SubscriptionPlan.id == SubscriptionOrder.plan_id)
            .where(SubscriptionOrder.id.in_(list(set(order_ids))))
        )
        for order_id, plan_name in result.all():
            details[("subscription_orders", order_id)] = {
                "plan_name": plan_name,
            }
    return details


async def _user_credit_remaining_map(db: AsyncSession, user_ids: list[str]) -> dict[str, float]:
    ids = list({user_id for user_id in user_ids if user_id})
    if not ids:
        return {}
    result = await db.execute(
        select(
            UserNonCommissionableCredit.user_id,
            func.coalesce(func.sum(UserNonCommissionableCredit.amount_remaining), 0.0),
        )
        .where(
            UserNonCommissionableCredit.user_id.in_(ids),
            UserNonCommissionableCredit.amount_remaining > 0,
        )
        .group_by(UserNonCommissionableCredit.user_id)
    )
    return {user_id: float(amount or 0.0) for user_id, amount in result.all()}


async def _event_credit_remaining_after_map(db: AsyncSession, events: list[DistributionRevenueEvent]) -> dict[str, float]:
    """Best-effort per-event gift balance after each event.

    The credit pool stores only the current remaining amount. Walk events backward
    so report rows can show the balance after that specific consumption instead
    of repeating the current balance on every historical row.
    """

    event_ids = {event.id for event in events if event.id}
    user_ids = list({event.user_id for event in events if event.user_id})
    if not event_ids or not user_ids:
        return {}
    running_by_user = await _user_credit_remaining_map(db, user_ids)
    result = await db.execute(
        select(
            DistributionRevenueEvent.id,
            DistributionRevenueEvent.user_id,
            DistributionRevenueEvent.excluded_amount,
        )
        .where(
            DistributionRevenueEvent.user_id.in_(user_ids),
            DistributionRevenueEvent.status == ACTIVE,
        )
        .order_by(
            DistributionRevenueEvent.user_id.asc(),
            DistributionRevenueEvent.occurred_at.desc(),
            DistributionRevenueEvent.created_at.desc(),
            DistributionRevenueEvent.id.desc(),
        )
    )
    remaining_after: dict[str, float] = {}
    for event_id, user_id, excluded_amount in result.all():
        current_remaining = float(running_by_user.get(user_id, 0.0) or 0.0)
        if event_id in event_ids:
            remaining_after[event_id] = round(current_remaining, 6)
        used_credit = max(0.0, float(excluded_amount or 0.0))
        if used_credit:
            running_by_user[user_id] = round(current_remaining + used_credit, 6)
    return remaining_after


async def _source_credit_remaining_map(db: AsyncSession, source_ids: list[str]) -> dict[str, float]:
    ids = list({source_id for source_id in source_ids if source_id})
    if not ids:
        return {}
    result = await db.execute(
        select(
            UserAttribution.current_source_id,
            func.coalesce(func.sum(UserNonCommissionableCredit.amount_remaining), 0.0),
        )
        .join(UserNonCommissionableCredit, UserNonCommissionableCredit.user_id == UserAttribution.user_id)
        .where(
            UserAttribution.current_source_id.in_(ids),
            UserNonCommissionableCredit.amount_remaining > 0,
        )
        .group_by(UserAttribution.current_source_id)
    )
    return {source_id: float(amount or 0.0) for source_id, amount in result.all()}


async def _source_credit_total_map(db: AsyncSession, source_ids: list[str]) -> dict[str, float]:
    ids = list({source_id for source_id in source_ids if source_id})
    if not ids:
        return {}
    result = await db.execute(
        select(
            UserAttribution.current_source_id,
            func.coalesce(func.sum(UserNonCommissionableCredit.amount_total), 0.0),
        )
        .join(UserNonCommissionableCredit, UserNonCommissionableCredit.user_id == UserAttribution.user_id)
        .where(
            UserAttribution.current_source_id.in_(ids),
            UserNonCommissionableCredit.amount_total > 0,
        )
        .group_by(UserAttribution.current_source_id)
    )
    return {source_id: float(amount or 0.0) for source_id, amount in result.all()}


@router.get("/reports/sales-performance")
async def sales_performance_report(
    start_date: str | None = None,
    end_date: str | None = None,
    source_id: str | None = None,
    user_id: str | None = None,
    user_q: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not _can_view_report_type(access, SOURCE_TYPE_SALES):
        raise HTTPException(status_code=403, detail="当前账号没有销售绩效权限")
    rows = await _report_rows(db, access=access, source_type=SOURCE_TYPE_SALES, start_date=start_date, end_date=end_date, source_id=source_id, user_id=user_id, user_q=user_q)
    summary_map = {}
    for event, source_name, username, email in rows:
        item = summary_map.setdefault(
            event.source_id,
            {"source_id": event.source_id, "source_name": source_name, "bound_user_count": 0, "recharge_amount": 0.0, "refund_amount": 0.0, "net_amount": 0.0},
        )
        amount = float(event.commissionable_amount or 0.0)
        if event.event_type == "recharge":
            item["recharge_amount"] += amount
        elif event.event_type == "recharge_refund":
            item["refund_amount"] += abs(amount)
        item["net_amount"] += amount

    for item in summary_map.values():
        item["recharge_amount"] = round(item["recharge_amount"], 6)
        item["refund_amount"] = round(item["refund_amount"], 6)
        item["net_amount"] = round(item["net_amount"], 6)
        item["bound_user_count"] = await db.scalar(select(func.count(UserAttribution.user_id)).where(UserAttribution.current_source_id == item["source_id"])) or 0

    credit_remaining = await _user_credit_remaining_map(db, [event.user_id for event, *_ in rows])
    return {
        "summary": list(summary_map.values()),
        "items": [
            _event_dict(event, source_name, username, email, credit_remaining.get(event.user_id, 0.0))
            for event, source_name, username, email in rows
        ],
    }


@router.get("/reports/partner-revenue")
async def partner_revenue_report(
    start_date: str | None = None,
    end_date: str | None = None,
    source_id: str | None = None,
    user_id: str | None = None,
    user_q: str | None = None,
    event_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not _can_view_report_type(access, SOURCE_TYPE_PARTNER):
        raise HTTPException(status_code=403, detail="当前账号没有渠道分成权限")
    rows = await _report_rows(
        db,
        access=access,
        source_type=SOURCE_TYPE_PARTNER,
        start_date=start_date,
        end_date=end_date,
        source_id=source_id,
        user_id=user_id,
        user_q=user_q,
        event_type=event_type,
    )
    summary_map = {}
    for event, source_name, username, email in rows:
        item = summary_map.setdefault(
            event.source_id,
            {
                "source_id": event.source_id,
                "source_name": source_name,
                "bound_user_count": 0,
                "api_usage_income": 0.0,
                "subscription_income": 0.0,
                "refund_amount": 0.0,
                "commissionable_income": 0.0,
                "commission_rate": float(event.commission_rate_snapshot or 0.0),
                "commission_amount": 0.0,
            },
        )
        amount = float(event.commissionable_amount or 0.0)
        if event.event_type == "api_usage":
            item["api_usage_income"] += amount
        elif event.event_type == "subscription":
            item["subscription_income"] += amount
        elif amount < 0:
            item["refund_amount"] += abs(amount)
        item["commissionable_income"] += amount
        item["commission_amount"] += float(event.commission_amount_snapshot or 0.0)

    source_credit_remaining = await _source_credit_remaining_map(db, list(summary_map.keys()))
    source_credit_total = await _source_credit_total_map(db, list(summary_map.keys()))
    for item in summary_map.values():
        for key in ("api_usage_income", "subscription_income", "refund_amount", "commissionable_income", "commission_amount"):
            item[key] = round(item[key], 6)
        item["bound_user_count"] = await db.scalar(select(func.count(UserAttribution.user_id)).where(UserAttribution.current_source_id == item["source_id"])) or 0
        item["non_commissionable_credit_remaining"] = round(source_credit_remaining.get(item["source_id"], 0.0), 6)
        item["non_commissionable_credit_total"] = round(source_credit_total.get(item["source_id"], 0.0), 6)

    events = [event for event, *_ in rows]
    credit_remaining = await _user_credit_remaining_map(db, [event.user_id for event in events])
    credit_remaining_after = await _event_credit_remaining_after_map(db, events)
    event_details = await _event_detail_map(db, events)
    return {
        "summary": list(summary_map.values()),
        "items": [
            _event_dict(
                event,
                source_name,
                username,
                email,
                credit_remaining.get(event.user_id, 0.0),
                event_details.get((event.business_table, event.business_id)),
                credit_remaining_after.get(event.id, credit_remaining.get(event.user_id, 0.0)),
            )
            for event, source_name, username, email in rows
        ],
    }


async def _export_report(
    rows: list,
    filename_prefix: str,
    *,
    include_credit_remaining: bool = False,
    credit_remaining_map: dict[str, float] | None = None,
):
    output = io.StringIO()
    writer = csv.writer(output)
    header = ["来源", "用户", "邮箱", "事件类型", "业务单号", "本次收入", "本次体验金抵扣", "计佣/绩效基数", "生效比例", "分成/绩效金额"]
    if include_credit_remaining:
        header.append("本条后剩余体验金")
    header.append("发生时间")
    writer.writerow(header)
    credit_remaining_map = credit_remaining_map or {}
    for event, source_name, username, email in rows:
        row = [
            source_name or "",
            username or "",
            email or "",
            event.event_type,
            event.reference_no or "",
            f"{float(event.gross_amount or 0.0):.6f}",
            f"{float(event.excluded_amount or 0.0):.6f}",
            f"{float(event.commissionable_amount or 0.0):.6f}",
            f"{float(event.commission_rate_snapshot or 0.0):.6f}",
            f"{float(event.commission_amount_snapshot or 0.0):.6f}",
        ]
        if include_credit_remaining:
            row.append(f"{float(credit_remaining_map.get(event.id, credit_remaining_map.get(event.user_id, 0.0))):.6f}")
        row.append(event.occurred_at.strftime("%Y-%m-%d %H:%M:%S") if event.occurred_at else "")
        writer.writerow(row)
    output.seek(0)
    filename = f"{filename_prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _export_sales_report(rows: list):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["来源", "用户", "邮箱", "事件类型", "业务单号", "充值金额", "发生时间"])
    for event, source_name, username, email in rows:
        writer.writerow([
            source_name or "",
            username or "",
            email or "",
            event.event_type,
            event.reference_no or "",
            f"{float(event.gross_amount or 0.0):.6f}",
            event.occurred_at.strftime("%Y-%m-%d %H:%M:%S") if event.occurred_at else "",
        ])
    output.seek(0)
    filename = f"sales_performance_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/sales-performance/export")
async def export_sales_performance(
    start_date: str | None = None,
    end_date: str | None = None,
    source_id: str | None = None,
    user_id: str | None = None,
    user_q: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not _can_view_report_type(access, SOURCE_TYPE_SALES):
        raise HTTPException(status_code=403, detail="当前账号没有销售绩效权限")
    rows = await _report_rows(db, access=access, source_type=SOURCE_TYPE_SALES, start_date=start_date, end_date=end_date, source_id=source_id, user_id=user_id, user_q=user_q)
    return await _export_sales_report(rows)


@router.get("/reports/partner-revenue/export")
async def export_partner_revenue(
    start_date: str | None = None,
    end_date: str | None = None,
    source_id: str | None = None,
    user_id: str | None = None,
    user_q: str | None = None,
    event_type: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not _can_view_report_type(access, SOURCE_TYPE_PARTNER):
        raise HTTPException(status_code=403, detail="当前账号没有渠道分成权限")
    rows = await _report_rows(
        db,
        access=access,
        source_type=SOURCE_TYPE_PARTNER,
        start_date=start_date,
        end_date=end_date,
        source_id=source_id,
        user_id=user_id,
        user_q=user_q,
        event_type=event_type,
    )
    credit_remaining = await _event_credit_remaining_after_map(db, [event for event, *_ in rows])
    return await _export_report(
        rows,
        "partner_revenue",
        include_credit_remaining=True,
        credit_remaining_map=credit_remaining,
    )


def _settlement_dict(
    settlement: DistributionSettlement,
    source_name: str | None = None,
    attachments: list[DistributionSettlementAttachment] | None = None,
) -> dict:
    return {
        "id": settlement.id,
        "source_id": settlement.source_id,
        "source_name": source_name,
        "period": settlement.period,
        "revenue_amount": float(settlement.revenue_amount or 0.0),
        "commission_rate": float(settlement.commission_rate or 0.0),
        "commission_amount": float(settlement.commission_amount or 0.0),
        "adjustment_amount": float(settlement.adjustment_amount or 0.0),
        "final_amount": float(settlement.final_amount or 0.0),
        "carry_in_amount": float(settlement.carry_in_amount or 0.0),
        "carry_out_amount": float(settlement.carry_out_amount or 0.0),
        "payable_amount": float(settlement.payable_amount if settlement.payable_amount is not None else settlement.final_amount or 0.0),
        "minimum_payout_amount": float(settlement.minimum_payout_amount or MINIMUM_PAYOUT_AMOUNT),
        "carried_from_settlement_id": settlement.carried_from_settlement_id,
        "carried_to_settlement_id": settlement.carried_to_settlement_id,
        "tax_withholding_amount": float(settlement.tax_withholding_amount or 0.0),
        "suggested_tax_amount": float(settlement.suggested_tax_amount or 0.0),
        "tax_policy": settlement.tax_policy,
        "tax_status": settlement.tax_status or "pending",
        "tax_confirmed_by": settlement.tax_confirmed_by,
        "tax_confirmed_at": settlement.tax_confirmed_at,
        "actual_paid_amount": float(settlement.actual_paid_amount or 0.0),
        "payment_method": settlement.payment_method,
        "payment_reference_no": settlement.payment_reference_no,
        "payment_remark": settlement.payment_remark,
        "invoice_status": settlement.invoice_status or "pending",
        "invoice_no": settlement.invoice_no,
        "invoice_remark": settlement.invoice_remark,
        "status": settlement.status,
        "generated_by": settlement.generated_by,
        "confirmed_by": settlement.confirmed_by,
        "paid_by": settlement.paid_by,
        "generated_at": settlement.generated_at,
        "confirmed_at": settlement.confirmed_at,
        "paid_at": settlement.paid_at,
        "remark": settlement.remark,
        "attachments": [_attachment_dict(item) for item in (attachments or [])],
    }


async def _settlement_attachments(db: AsyncSession, settlement_id: str) -> list[DistributionSettlementAttachment]:
    return (
        await db.execute(
            select(DistributionSettlementAttachment)
            .where(DistributionSettlementAttachment.settlement_id == settlement_id)
            .order_by(DistributionSettlementAttachment.uploaded_at.desc(), DistributionSettlementAttachment.id.desc())
        )
    ).scalars().all()


async def _has_settlement_attachment(db: AsyncSession, settlement_id: str, attachment_type: str) -> bool:
    count = await db.scalar(
        select(func.count(DistributionSettlementAttachment.id)).where(
            DistributionSettlementAttachment.settlement_id == settlement_id,
            DistributionSettlementAttachment.attachment_type == attachment_type,
        )
    )
    return bool(count)


async def _get_settlement_row_for_access(
    db: AsyncSession,
    settlement_id: str,
    access: DistributionAccessContext,
) -> tuple[DistributionSettlement, DistributionSource]:
    row = (
        await db.execute(
            select(DistributionSettlement, DistributionSource)
            .join(DistributionSource, DistributionSource.id == DistributionSettlement.source_id)
            .where(
                DistributionSettlement.id == settlement_id,
                _source_visibility_condition(access, SOURCE_TYPE_PARTNER),
            )
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="结算单不存在")
    return row[0], row[1]


@router.get("/settlements")
async def list_settlements(
    source_id: str | None = None,
    period: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not access.can_view_settlements:
        raise HTTPException(status_code=403, detail="当前账号没有渠道结算单权限")
    query = (
        select(DistributionSettlement, DistributionSource.name)
        .join(DistributionSource, DistributionSource.id == DistributionSettlement.source_id)
        .order_by(DistributionSettlement.generated_at.desc())
    )
    filters = [_source_visibility_condition(access, SOURCE_TYPE_PARTNER)]
    if source_id:
        filters.append(DistributionSettlement.source_id == source_id)
    if period:
        filters.append(DistributionSettlement.period == period)
    if status:
        filters.append(DistributionSettlement.status == status)
    if filters:
        query = query.where(and_(*filters))
    rows = (await db.execute(query)).all()
    return [_settlement_dict(s, name) for s, name in rows]


@router.post("/settlements/generate")
async def generate_settlement(
    data: SettlementGenerateRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    try:
        settlement = await generate_partner_settlement(db, source_id=data.source_id, period=data.period, operator=admin.username, remark=data.remark)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    source = await db.scalar(select(DistributionSource).where(DistributionSource.id == settlement.source_id))
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="generate_distribution_settlement",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=f"{source.name if source else settlement.source_id} {settlement.period}",
            detail=f"生成渠道结算单，周期={settlement.period}，本月分成=¥{float(settlement.final_amount or 0.0):.2f}，历史结转=¥{float(settlement.carry_in_amount or 0.0):.2f}，应付=¥{float(settlement.payable_amount or 0.0):.2f}",
        )
    )
    return _settlement_dict(settlement, source.name if source else None)


@router.get("/settlements/{settlement_id}")
async def get_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not access.can_view_settlements:
        raise HTTPException(status_code=403, detail="当前账号没有渠道结算单权限")
    settlement, source = await _get_settlement_row_for_access(db, settlement_id, access)
    lines = (
        await db.execute(
            select(DistributionSettlementLine, User.username, User.email)
            .join(User, User.id == DistributionSettlementLine.user_id)
            .where(DistributionSettlementLine.settlement_id == settlement_id)
            .order_by(DistributionSettlementLine.occurred_at.asc())
        )
    ).all()
    attachments = await _settlement_attachments(db, settlement_id)
    data = _settlement_dict(settlement, source.name, attachments)
    data["lines"] = [
        {
            "id": line.id,
            "revenue_event_id": line.revenue_event_id,
            "event_type": line.event_type,
            "user_id": line.user_id,
            "username": username,
            "email": email,
            "reference_no": line.reference_no,
            "commissionable_amount": float(line.commissionable_amount or 0.0),
            "commission_rate": float(line.commission_rate or 0.0),
            "commission_amount": float(line.commission_amount or 0.0),
            "occurred_at": line.occurred_at,
        }
        for line, username, email in lines
    ]
    return data


@router.post("/settlements/{settlement_id}/confirm")
async def confirm_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    settlement = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id).with_for_update())
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if settlement.status != "draft":
        raise HTTPException(status_code=400, detail="只有草稿结算单可以确认")
    if not settlement.payable_amount:
        settlement.payable_amount = round(float(settlement.final_amount or 0.0) + float(settlement.carry_in_amount or 0.0), 6)
    settlement.status = "confirmed"
    settlement.confirmed_by = admin.username
    settlement.confirmed_at = now_shanghai()
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="confirm_distribution_settlement",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=settlement.period,
            detail=f"确认渠道结算单，周期={settlement.period}，应付=¥{float(settlement.payable_amount or 0.0):.2f}",
        )
    )
    return {"message": "已确认"}


@router.post("/settlements/{settlement_id}/mark-paid")
async def mark_settlement_paid(
    settlement_id: str,
    data: SettlementPaidRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    row = (
        await db.execute(
            select(DistributionSettlement, DistributionSource)
            .join(DistributionSource, DistributionSource.id == DistributionSettlement.source_id)
            .where(DistributionSettlement.id == settlement_id)
            .with_for_update()
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="结算单不存在")
    settlement, source = row
    if settlement.status != "confirmed":
        raise HTTPException(status_code=400, detail="只有已确认结算单可以登记付款")
    payable_amount = round(float(settlement.payable_amount if settlement.payable_amount is not None else settlement.final_amount or 0.0), 6)
    minimum_payout = float(settlement.minimum_payout_amount or MINIMUM_PAYOUT_AMOUNT)
    if payable_amount < minimum_payout:
        raise HTTPException(status_code=400, detail=f"应付金额低于 ¥{minimum_payout:.2f}，请结转到下月")
    tax_amount = round(float(data.tax_withholding_amount or 0.0), 6)
    expected_paid = round(payable_amount - tax_amount, 6)
    if expected_paid < -0.000001:
        raise HTTPException(status_code=400, detail="扣税金额不能大于应付金额")
    actual_paid = round(float(expected_paid if data.actual_paid_amount is None else data.actual_paid_amount), 6)
    if abs(actual_paid - expected_paid) > 0.01:
        raise HTTPException(status_code=400, detail="实付金额必须等于应付金额减扣税金额")
    if not await _has_settlement_attachment(db, settlement.id, "payment_voucher"):
        raise HTTPException(status_code=400, detail="请先上传付款凭证")
    if source.invoice_required and not await _has_settlement_attachment(db, settlement.id, "invoice"):
        raise HTTPException(status_code=400, detail="该渠道要求发票，请先上传发票文件")
    if source.invoice_required and data.invoice_status not in (None, "received"):
        raise HTTPException(status_code=400, detail="该渠道要求发票，发票状态必须为已收票")
    settlement.status = "paid"
    settlement.paid_by = admin.username
    settlement.paid_at = now_shanghai()
    settlement.tax_withholding_amount = tax_amount
    settlement.actual_paid_amount = actual_paid
    settlement.payment_method = data.payment_method
    settlement.payment_reference_no = _clean_str(data.payment_reference_no)
    settlement.payment_remark = _clean_str(data.payment_remark or data.remark)
    settlement.invoice_status = data.invoice_status or ("received" if source.invoice_required else "not_required")
    settlement.invoice_no = _clean_str(data.invoice_no)
    settlement.invoice_remark = _clean_str(data.invoice_remark)
    settlement.tax_policy = data.tax_policy or settlement.tax_policy or ("individual_labor" if source.payout_recipient_type == "individual" else ("invoice_company" if source.invoice_required else "manual"))
    settlement.tax_status = data.tax_status or ("confirmed" if tax_amount > 0 else "not_required")
    if settlement.tax_status == "confirmed":
        settlement.tax_confirmed_by = admin.username
        settlement.tax_confirmed_at = now_shanghai()
    if data.remark and not settlement.remark:
        settlement.remark = data.remark
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="mark_distribution_settlement_paid",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=f"{source.name} {settlement.period}",
            detail=f"登记渠道结算付款，应付=¥{payable_amount:.2f}，扣税=¥{tax_amount:.2f}，实付=¥{actual_paid:.2f}，方式={settlement.payment_method}，流水={settlement.payment_reference_no}",
        )
    )
    return {"message": "已登记付款"}


@router.post("/settlements/{settlement_id}/defer")
async def defer_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    settlement = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id).with_for_update())
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if settlement.status != "confirmed":
        raise HTTPException(status_code=400, detail="只有已确认结算单可以结转")
    payable_amount = round(float(settlement.payable_amount if settlement.payable_amount is not None else settlement.final_amount or 0.0), 6)
    minimum_payout = float(settlement.minimum_payout_amount or MINIMUM_PAYOUT_AMOUNT)
    if payable_amount >= minimum_payout:
        raise HTTPException(status_code=400, detail=f"应付金额已达到 ¥{minimum_payout:.2f}，不能结转")
    settlement.status = "deferred"
    settlement.carry_out_amount = payable_amount
    settlement.actual_paid_amount = 0.0
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="defer_distribution_settlement",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=settlement.period,
            detail=f"确认结转渠道结算单，周期={settlement.period}，结转金额=¥{payable_amount:.2f}",
        )
    )
    return {"message": "已结转"}


@router.post("/settlements/{settlement_id}/void")
async def void_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    settlement = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id).with_for_update())
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if settlement.status != "draft":
        raise HTTPException(status_code=400, detail="只有草稿结算单可以作废")
    events = (
        await db.execute(
            select(DistributionRevenueEvent)
            .where(DistributionRevenueEvent.settlement_id == settlement.id)
            .with_for_update()
        )
    ).scalars().all()
    for event in events:
        event.settlement_id = None
    if settlement.carried_from_settlement_id:
        previous = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement.carried_from_settlement_id).with_for_update())
        if previous and previous.carried_to_settlement_id == settlement.id:
            previous.carried_to_settlement_id = None
    settlement.status = "void"
    db.add(
        AuditLog(
            user_id=_.id,
            username=_.username,
            action="void_distribution_settlement",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=settlement.period,
            detail=f"作废渠道结算单，周期={settlement.period}",
        )
    )
    return {"message": "已作废"}


@router.delete("/settlements/{settlement_id}")
async def delete_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_super_admin),
):
    settlement = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id).with_for_update())
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if settlement.status != "void":
        raise HTTPException(status_code=400, detail="只有已作废结算单可以删除")
    events = (
        await db.execute(
            select(DistributionRevenueEvent)
            .where(DistributionRevenueEvent.settlement_id == settlement.id)
            .with_for_update()
        )
    ).scalars().all()
    for event in events:
        event.settlement_id = None
    attachments = await _settlement_attachments(db, settlement.id)
    for attachment in attachments:
        if attachment.storage_path and os.path.isfile(attachment.storage_path):
            try:
                os.remove(attachment.storage_path)
            except OSError:
                pass
    await db.execute(delete(DistributionSettlementLine).where(DistributionSettlementLine.settlement_id == settlement.id))
    await db.execute(delete(DistributionSettlementAttachment).where(DistributionSettlementAttachment.settlement_id == settlement.id))
    db.add(
        AuditLog(
            user_id=_.id,
            username=_.username,
            action="delete_distribution_settlement",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=settlement.period,
            detail=f"删除已作废渠道结算单，周期={settlement.period}",
        )
    )
    await db.delete(settlement)
    return {"message": "已删除"}


@router.post("/settlements/{settlement_id}/attachments")
async def upload_settlement_attachment(
    settlement_id: str,
    attachment_type: str = Form(...),
    remark: str | None = Form(default=None),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    if attachment_type not in ATTACHMENT_TYPES:
        raise HTTPException(status_code=400, detail="不支持的附件类型")
    settlement = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id))
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if settlement.status == "void":
        raise HTTPException(status_code=400, detail="已作废结算单不能上传附件")
    if settlement.status == "paid":
        raise HTTPException(status_code=400, detail="已付款结算单不能上传附件")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传文件为空")
    if len(content) > MAX_ATTACHMENT_SIZE:
        raise HTTPException(status_code=400, detail="附件不能超过 10MB")
    original_name = os.path.basename(file.filename or "attachment")
    ext = os.path.splitext(original_name)[1].lower()
    content_type = (file.content_type or mimetypes.guess_type(original_name)[0] or "application/octet-stream").lower()
    if not ext:
        ext = mimetypes.guess_extension(content_type) or ".pdf"
    if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise HTTPException(status_code=400, detail="仅支持 PDF、JPG、PNG 附件")

    target_dir = ATTACHMENT_ROOT / settlement_id
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    storage_path = target_dir / safe_name
    with open(storage_path, "wb") as handle:
        handle.write(content)

    attachment = DistributionSettlementAttachment(
        id=str(uuid.uuid4()),
        settlement_id=settlement_id,
        attachment_type=attachment_type,
        file_name=original_name,
        storage_path=str(storage_path),
        content_type=content_type,
        file_size=len(content),
        uploaded_by=admin.username,
        uploaded_at=now_shanghai(),
        remark=_clean_str(remark),
    )
    db.add(attachment)
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="upload_distribution_settlement_attachment",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=settlement.period,
            detail=f"上传结算单附件，类型={attachment_type}，文件={original_name}",
        )
    )
    await db.flush()
    return {"message": "上传成功", "attachment": _attachment_dict(attachment)}


@router.get("/settlements/{settlement_id}/attachments/{attachment_id}")
async def download_settlement_attachment(
    settlement_id: str,
    attachment_id: str,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    access = await _access_or_unrestricted_for_direct_call(db, _)
    if not access.can_view_settlements:
        raise HTTPException(status_code=403, detail="当前账号没有渠道结算单权限")
    await _get_settlement_row_for_access(db, settlement_id, access)
    attachment = await db.scalar(
        select(DistributionSettlementAttachment).where(
            DistributionSettlementAttachment.id == attachment_id,
            DistributionSettlementAttachment.settlement_id == settlement_id,
        )
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="附件不存在")
    if not attachment.storage_path or not os.path.isfile(attachment.storage_path):
        raise HTTPException(status_code=404, detail="附件文件不存在")
    return FileResponse(
        attachment.storage_path,
        media_type=attachment.content_type or "application/octet-stream",
        filename=attachment.file_name,
    )


@router.delete("/settlements/{settlement_id}/attachments/{attachment_id}")
async def delete_settlement_attachment(
    settlement_id: str,
    attachment_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    settlement = await db.scalar(select(DistributionSettlement).where(DistributionSettlement.id == settlement_id))
    if not settlement:
        raise HTTPException(status_code=404, detail="结算单不存在")
    if settlement.status == "paid":
        raise HTTPException(status_code=400, detail="已付款结算单不能删除附件")
    attachment = await db.scalar(
        select(DistributionSettlementAttachment).where(
            DistributionSettlementAttachment.id == attachment_id,
            DistributionSettlementAttachment.settlement_id == settlement_id,
        )
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="附件不存在")
    if attachment.storage_path and os.path.isfile(attachment.storage_path):
        try:
            os.remove(attachment.storage_path)
        except OSError:
            pass
    db.add(
        AuditLog(
            user_id=admin.id,
            username=admin.username,
            action="delete_distribution_settlement_attachment",
            target_type="distribution_settlement",
            target_id=settlement.id,
            target_name=settlement.period,
            detail=f"删除结算单附件，类型={attachment.attachment_type}，文件={attachment.file_name}",
        )
    )
    await db.delete(attachment)
    return {"message": "已删除"}


def _settlement_status_export_label(status: str | None) -> str:
    return {
        "draft": "草稿",
        "confirmed": "已确认",
        "deferred": "已结转",
        "paid": "已付款",
        "void": "已作废",
    }.get(status or "", status or "")


def _tax_status_export_label(status: str | None) -> str:
    return {
        "not_required": "不需要",
        "pending": "待确认",
        "confirmed": "已确认",
    }.get(status or "", status or "")


def _payment_method_export_label(method: str | None) -> str:
    return {
        "bank_transfer": "银行转账",
        "alipay": "支付宝",
        "wechat": "微信",
        "other": "其他",
    }.get(method or "", method or "")


def _invoice_status_export_label(status: str | None) -> str:
    return {
        "not_required": "不需要",
        "pending": "待收票",
        "received": "已收票",
        "exception": "异常",
    }.get(status or "", status or "")


@router.get("/settlements/{settlement_id}/export")
async def export_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
    _: DistributionAccessContext = Depends(require_distribution_access),
):
    data = await get_settlement(settlement_id, db, _)
    payment_method = _payment_method_export_label(data["payment_method"])
    invoice_status = data["invoice_status"] or "pending"
    invoice_status_label = _invoice_status_export_label(invoice_status)
    attachment_summary = "；".join(f"{item['attachment_type']}:{item['file_name']}" for item in data.get("attachments", [])) or "无附件"
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["结算单", data["id"]])
    writer.writerow(["渠道", data["source_name"] or data["source_id"]])
    writer.writerow(["周期", data["period"]])
    writer.writerow(["状态", _settlement_status_export_label(data["status"])])
    writer.writerow(["本月收入", f"{data['revenue_amount']:.6f}"])
    writer.writerow(["渠道分成", f"{data['commission_amount']:.6f}"])
    writer.writerow(["调整金额", f"{data['adjustment_amount']:.6f}"])
    writer.writerow(["历史结转", f"{data['carry_in_amount']:.6f}"])
    writer.writerow(["应付金额", f"{data['payable_amount']:.6f}"])
    writer.writerow(["最低打款金额", f"{data['minimum_payout_amount']:.6f}"])
    writer.writerow(["本期结转", f"{data['carry_out_amount']:.6f}"])
    writer.writerow(["扣税金额", f"{data['tax_withholding_amount']:.6f}"])
    writer.writerow(["实付金额", f"{data['actual_paid_amount']:.6f}"])
    writer.writerow(["税费状态", _tax_status_export_label(data["tax_status"] or "pending")])
    writer.writerow(["付款方式", payment_method or "未登记"])
    writer.writerow(["付款流水号", data["payment_reference_no"] or "未登记"])
    writer.writerow(["付款时间", data["paid_at"].strftime("%Y-%m-%d %H:%M:%S") if data["paid_at"] else "未付款"])
    writer.writerow(["发票状态", invoice_status_label])
    writer.writerow(["发票号", data["invoice_no"] or ("不需要" if invoice_status == "not_required" else "未登记")])
    writer.writerow(["附件清单", attachment_summary])
    writer.writerow([])
    writer.writerow(["用户", "邮箱", "事件类型", "业务单号", "本次收入", "分成比例", "分成金额", "发生时间"])
    for line in data["lines"]:
        writer.writerow([
            line["username"] or line["user_id"],
            line["email"] or "",
            line["event_type"],
            line["reference_no"] or "",
            f"{line['commissionable_amount']:.6f}",
            f"{line['commission_rate']:.6f}",
            f"{line['commission_amount']:.6f}",
            line["occurred_at"].strftime("%Y-%m-%d %H:%M:%S") if line["occurred_at"] else "",
        ])
    output.seek(0)
    filename = f"distribution_settlement_{data['period']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter(["\ufeff" + output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
