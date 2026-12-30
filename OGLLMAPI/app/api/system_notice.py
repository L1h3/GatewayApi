from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user, is_super_admin
from app.database import get_db
from app.models.system_notice import SystemNotice
from app.models.user import User
from app.api.feedback import _normalize_targets, _resolve_recipients
from app.config import now_shanghai

router = APIRouter(prefix="/system-notices", tags=["系统通知"])


class SystemNoticeCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=5000)
    level: str = Field(default="info")
    action_path: str | None = Field(default=None, max_length=255)
    expires_in_days: int | None = Field(default=7, ge=1, le=365)
    target_user_id: str | None = None
    target_user_ids: list[str] = Field(default_factory=list)


def _serialize(item: SystemNotice, current_user_id: str) -> dict:
    return {
        "id": item.id,
        "org_id": item.org_id,
        "title": item.title,
        "content": item.content,
        "level": item.level,
        "action_path": item.action_path,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "read_at": item.read_at.isoformat() if item.read_at else None,
        "expires_at": item.expires_at.isoformat() if item.expires_at else None,
        "sender": {
            "id": item.sender_user_id,
            "username": item.sender_username,
            "role": item.sender_role,
        },
        "recipient": {
            "id": item.recipient_user_id,
            "username": item.recipient_username,
            "role": item.recipient_role,
        },
        "is_sender": item.sender_user_id == current_user_id,
        "is_recipient": item.recipient_user_id == current_user_id,
    }


def _serialize_group(items: list[SystemNotice], current_user_id: str) -> dict:
    first = items[0]
    read_count = sum(1 for item in items if item.status == "read")
    recipient_count = len(items)
    unread_count = recipient_count - read_count
    return {
        "id": first.id,
        "org_id": first.org_id,
        "title": first.title,
        "content": first.content,
        "level": first.level,
        "action_path": first.action_path,
        "status": "read" if unread_count == 0 else "active",
        "created_at": first.created_at.isoformat() if first.created_at else None,
        "read_at": None,
        "expires_at": first.expires_at.isoformat() if first.expires_at else None,
        "sender": {
            "id": first.sender_user_id,
            "username": first.sender_username,
            "role": first.sender_role,
        },
        "recipient": {
            "id": "batch",
            "username": f"{recipient_count} 人",
            "role": "batch",
        },
        "is_sender": first.sender_user_id == current_user_id,
        "is_recipient": False,
        "is_grouped": True,
        "recipient_count": recipient_count,
        "read_count": read_count,
        "unread_count": unread_count,
    }


def _group_sent_notices(items: list[SystemNotice], current_user_id: str) -> list[dict]:
    groups: dict[tuple, list[SystemNotice]] = {}
    order: list[tuple] = []
    for item in items:
        key = (
            item.sender_user_id,
            item.title,
            item.content,
            item.level,
            item.action_path,
            item.created_at,
        )
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(item)
    return [_serialize_group(groups[key], current_user_id) for key in order]


@router.get("")
async def list_system_notices(
    box: str = Query("all", pattern="^(all|inbox|sent)$"),
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(SystemNotice)
    if box == "inbox":
        query = query.where(SystemNotice.recipient_user_id == user.id)
    elif box == "sent":
        query = query.where(SystemNotice.sender_user_id == user.id)
    else:
        query = query.where(or_(SystemNotice.sender_user_id == user.id, SystemNotice.recipient_user_id == user.id))
    if status:
        query = query.where(SystemNotice.status == status)
    query = query.order_by(SystemNotice.created_at.desc())
    result = await db.execute(query)
    items = result.scalars().all()
    if box == "sent":
        return _group_sent_notices(items, user.id)
    return [_serialize(item, user.id) for item in items]


@router.get("/summary")
async def get_system_notice_summary(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    inbox_total = await db.scalar(
        select(func.count(SystemNotice.id)).where(SystemNotice.recipient_user_id == user.id)
    ) or 0
    inbox_unread = await db.scalar(
        select(func.count(SystemNotice.id)).where(
            SystemNotice.recipient_user_id == user.id,
            SystemNotice.status == "active",
        )
    ) or 0
    sent_total = await db.scalar(
        select(func.count(SystemNotice.id)).where(SystemNotice.sender_user_id == user.id)
    ) or 0
    sent_unread = await db.scalar(
        select(func.count(SystemNotice.id)).where(
            SystemNotice.sender_user_id == user.id,
            SystemNotice.status == "active",
        )
    ) or 0
    return {
        "inbox_total": inbox_total,
        "inbox_unread": inbox_unread,
        "sent_total": sent_total,
        "sent_unread": sent_unread,
    }


@router.post("")
async def create_system_notice(
    data: SystemNoticeCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not is_super_admin(user):
        raise HTTPException(403, "只有超级管理员可以发送系统通知")

    recipients = await _resolve_recipients(db, user, _normalize_targets(data))
    level = data.level if data.level in {"info", "warning", "error"} else "info"
    expires_at = None
    if data.expires_in_days:
        expires_at = now_shanghai() + timedelta(days=data.expires_in_days)

    created_at = now_shanghai()
    created_items: list[SystemNotice] = []
    for recipient in recipients:
        item = SystemNotice(
            org_id=recipient.org_id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            recipient_user_id=recipient.id,
            recipient_username=recipient.username,
            recipient_role=recipient.role,
            title=data.title.strip(),
            content=data.content.strip(),
            level=level,
            action_path=(data.action_path or "").strip() or None,
            status="active",
            created_at=created_at,
            expires_at=expires_at,
        )
        db.add(item)
        created_items.append(item)
    await db.flush()
    return {
        "created_count": len(created_items),
        "items": [_serialize(item, user.id) for item in created_items],
    }


@router.post("/{notice_id}/read")
async def mark_system_notice_read(
    notice_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = await db.execute(select(SystemNotice).where(SystemNotice.id == notice_id))
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(404, "系统通知不存在")
    if item.recipient_user_id != user.id:
        raise HTTPException(403, "只有接收人可以标记已读")
    if item.status != "read":
        item.status = "read"
        item.read_at = now_shanghai()
        await db.flush()
    return {"message": "已读"}
