from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution import DistributionSource, DistributionUserRole
from app.models.user import User


ROLE_SUPER_ADMIN = "super_admin"
SOURCE_TYPE_SALES = "sales_rep"
SOURCE_TYPE_PARTNER = "partner_channel"

DISTRIBUTION_ROLE_CHANNEL_ADMIN = "channel_admin"
DISTRIBUTION_ROLE_CHANNEL_OWNER = "channel_owner"
DISTRIBUTION_ROLE_SALES_REP = "sales_rep"

DISTRIBUTION_ROLE_OPTIONS = (
    {
        "role_code": DISTRIBUTION_ROLE_CHANNEL_ADMIN,
        "label": "渠道管理员",
        "scope": "all_partner_channels",
        "requires_source": False,
        "source_type": SOURCE_TYPE_PARTNER,
    },
    {
        "role_code": DISTRIBUTION_ROLE_CHANNEL_OWNER,
        "label": "渠道拥有者",
        "scope": "bound_partner_channels",
        "requires_source": True,
        "source_type": SOURCE_TYPE_PARTNER,
    },
    {
        "role_code": DISTRIBUTION_ROLE_SALES_REP,
        "label": "内部销售",
        "scope": "bound_sales_sources",
        "requires_source": True,
        "source_type": SOURCE_TYPE_SALES,
    },
)

VALID_DISTRIBUTION_ROLE_CODES = {item["role_code"] for item in DISTRIBUTION_ROLE_OPTIONS}
ROLE_REQUIRED_SOURCE_TYPE = {
    DISTRIBUTION_ROLE_CHANNEL_OWNER: SOURCE_TYPE_PARTNER,
    DISTRIBUTION_ROLE_SALES_REP: SOURCE_TYPE_SALES,
}

DISTRIBUTION_ROLE_SOURCE_TYPE = {
    SOURCE_TYPE_PARTNER: DISTRIBUTION_ROLE_CHANNEL_OWNER,
    SOURCE_TYPE_SALES: DISTRIBUTION_ROLE_SALES_REP,
}


@dataclass
class DistributionAccessContext:
    user: User | None
    is_super_admin: bool = False
    role_assignments: list[dict[str, Any]] = field(default_factory=list)
    role_codes: set[str] = field(default_factory=set)
    partner_source_ids: set[str] = field(default_factory=set)
    sales_source_ids: set[str] = field(default_factory=set)
    can_view_all_partner_sources: bool = False

    @classmethod
    def unrestricted(cls, user: User | None = None) -> "DistributionAccessContext":
        return cls(
            user=user,
            is_super_admin=True,
            role_codes=set(VALID_DISTRIBUTION_ROLE_CODES),
            can_view_all_partner_sources=True,
        )

    @property
    def can_view_partner(self) -> bool:
        return self.is_super_admin or self.can_view_all_partner_sources or bool(self.partner_source_ids)

    @property
    def can_view_sales(self) -> bool:
        return self.is_super_admin or bool(self.sales_source_ids)

    @property
    def can_access_distribution(self) -> bool:
        return self.is_super_admin or self.can_view_partner or self.can_view_sales

    @property
    def can_view_sources(self) -> bool:
        return self.can_access_distribution

    @property
    def can_view_attributions(self) -> bool:
        return self.can_access_distribution

    @property
    def can_view_settlements(self) -> bool:
        return self.is_super_admin or self.can_view_partner

    @property
    def can_export(self) -> bool:
        return self.can_access_distribution

    @property
    def can_manage_sources(self) -> bool:
        return self.is_super_admin

    @property
    def can_manage_attributions(self) -> bool:
        return self.is_super_admin

    @property
    def can_manage_settlements(self) -> bool:
        return self.is_super_admin

    @property
    def can_manage_distribution_roles(self) -> bool:
        return self.is_super_admin

    def allowed_source_ids(self, source_type: str) -> set[str] | None:
        """Return None when all sources of the requested type are visible."""

        if self.is_super_admin:
            return None
        if source_type == SOURCE_TYPE_PARTNER:
            if self.can_view_all_partner_sources:
                return None
            return set(self.partner_source_ids)
        if source_type == SOURCE_TYPE_SALES:
            return set(self.sales_source_ids)
        return set()

    def permissions_dict(self) -> dict[str, bool]:
        return {
            "can_access_distribution": self.can_access_distribution,
            "can_view_sources": self.can_view_sources,
            "can_view_attributions": self.can_view_attributions,
            "can_view_sales": self.can_view_sales,
            "can_view_partner": self.can_view_partner,
            "can_view_settlements": self.can_view_settlements,
            "can_export": self.can_export,
            "can_manage_sources": self.can_manage_sources,
            "can_manage_attributions": self.can_manage_attributions,
            "can_manage_settlements": self.can_manage_settlements,
            "can_manage_distribution_roles": self.can_manage_distribution_roles,
        }


def _role_assignment_dict(role: DistributionUserRole, source: DistributionSource | None) -> dict[str, Any]:
    return {
        "id": role.id,
        "user_id": role.user_id,
        "role_code": role.role_code,
        "source_id": role.source_id,
        "source_type": role.source_type or (source.type if source else None),
        "source_name": source.name if source else None,
        "status": role.status,
        "created_by": role.created_by,
        "created_at": role.created_at,
        "updated_at": role.updated_at,
    }


async def build_distribution_access_context(db: AsyncSession, user: User) -> DistributionAccessContext:
    if user.role == ROLE_SUPER_ADMIN:
        return DistributionAccessContext.unrestricted(user)

    base_distribution_role = getattr(user, "distribution_role", None)
    rows = (
        await db.execute(
            select(DistributionUserRole, DistributionSource)
            .outerjoin(DistributionSource, DistributionSource.id == DistributionUserRole.source_id)
            .where(
                DistributionUserRole.user_id == user.id,
                DistributionUserRole.status == "active",
            )
        )
    ).all()

    context = DistributionAccessContext(user=user)
    if base_distribution_role in VALID_DISTRIBUTION_ROLE_CODES:
        context.role_codes.add(base_distribution_role)
        if base_distribution_role == DISTRIBUTION_ROLE_CHANNEL_ADMIN:
            context.can_view_all_partner_sources = True
            context.role_assignments.append({
                "id": f"user:{user.id}:channel_admin",
                "user_id": user.id,
                "role_code": DISTRIBUTION_ROLE_CHANNEL_ADMIN,
                "source_id": None,
                "source_type": SOURCE_TYPE_PARTNER,
                "source_name": None,
                "status": "active",
                "created_by": None,
                "created_at": None,
                "updated_at": None,
            })

    for role, source in rows:
        if base_distribution_role and role.role_code != base_distribution_role:
            continue
        context.role_assignments.append(_role_assignment_dict(role, source))
        context.role_codes.add(role.role_code)
        if role.role_code == DISTRIBUTION_ROLE_CHANNEL_ADMIN:
            context.can_view_all_partner_sources = True
        elif role.role_code == DISTRIBUTION_ROLE_CHANNEL_OWNER:
            if role.source_id and (role.source_type or (source.type if source else None)) == SOURCE_TYPE_PARTNER:
                context.partner_source_ids.add(role.source_id)
        elif role.role_code == DISTRIBUTION_ROLE_SALES_REP:
            if role.source_id and (role.source_type or (source.type if source else None)) == SOURCE_TYPE_SALES:
                context.sales_source_ids.add(role.source_id)
    return context


def distribution_role_label(role_code: str | None) -> str:
    return {
        DISTRIBUTION_ROLE_CHANNEL_ADMIN: "渠道管理员",
        DISTRIBUTION_ROLE_CHANNEL_OWNER: "渠道拥有者",
        DISTRIBUTION_ROLE_SALES_REP: "内部销售",
    }.get(role_code or "", role_code or "")
