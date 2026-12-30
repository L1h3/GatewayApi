from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import get_current_user, is_org_admin, is_super_admin
from app.database import get_db
from app.models.feedback import FeedbackItem
from app.models.feedback_message import FeedbackMessage
from app.models.organization import Organization
from app.models.user import User
from app.config import now_shanghai

router = APIRouter(prefix="/feedback", tags=["反馈中心"])


class FeedbackCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=5000)
    priority: str = Field(default="normal")
    target_user_id: str | None = None
    target_user_ids: list[str] = Field(default_factory=list)


class FeedbackReply(BaseModel):
    reply_content: str = Field(min_length=1, max_length=5000)
    close_after_reply: bool = False


def _serialize_message(message: FeedbackMessage, current_user_id: str) -> dict:
    return {
        "id": message.id,
        "content": message.content,
        "created_at": message.created_at.isoformat() if message.created_at else None,
        "sender": {
            "id": message.sender_user_id,
            "username": message.sender_username,
            "role": message.sender_role,
        },
        "is_sender": message.sender_user_id == current_user_id,
    }


def _build_legacy_messages(item: FeedbackItem) -> list[dict]:
    timeline = [
        {
            "id": f"{item.id}:initial",
            "content": item.content,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "sender": {
                "id": item.sender_user_id,
                "username": item.sender_username,
                "role": item.sender_role,
            },
        }
    ]
    if item.reply_content:
        timeline.append(
            {
                "id": f"{item.id}:reply",
                "content": item.reply_content,
                "created_at": item.replied_at.isoformat() if item.replied_at else None,
                "sender": {
                    "id": item.recipient_user_id,
                    "username": item.recipient_username,
                    "role": item.recipient_role,
                },
            }
        )
    return timeline


def _feedback_last_message_at(item: FeedbackItem) -> datetime | None:
    return (
        getattr(item, "last_message_at", None)
        or item.replied_at
        or item.created_at
    )


def _participant_last_read_at(item: FeedbackItem, current_user_id: str) -> datetime | None:
    if item.sender_user_id == current_user_id:
        return getattr(item, "sender_last_read_at", None)
    if item.recipient_user_id == current_user_id:
        return getattr(item, "recipient_last_read_at", None)
    return None


def _has_new_message(item: FeedbackItem, current_user_id: str) -> bool:
    if not item.last_sender_user_id or item.last_sender_user_id == current_user_id:
        return False
    last_message_at = _feedback_last_message_at(item)
    if not last_message_at:
        return False
    last_read_at = _participant_last_read_at(item, current_user_id)
    return last_read_at is None or last_read_at < last_message_at


def _mark_feedback_read(item: FeedbackItem, current_user_id: str, read_at: datetime | None = None) -> None:
    effective_read_at = read_at or _feedback_last_message_at(item) or now_shanghai()
    if item.sender_user_id == current_user_id:
        current_read_at = getattr(item, "sender_last_read_at", None)
        if current_read_at is None or current_read_at < effective_read_at:
            item.sender_last_read_at = effective_read_at
        return
    if item.recipient_user_id == current_user_id:
        current_read_at = getattr(item, "recipient_last_read_at", None)
        if current_read_at is None or current_read_at < effective_read_at:
            item.recipient_last_read_at = effective_read_at


def _serialize(item: FeedbackItem, current_user_id: str, messages: list[FeedbackMessage] | None = None) -> dict:
    timeline = messages if messages is not None else []
    serialized_messages = (
        [_serialize_message(message, current_user_id) for message in timeline]
        if timeline
        else [
            {
                **message,
                "is_sender": message["sender"]["id"] == current_user_id,
            }
            for message in _build_legacy_messages(item)
        ]
    )
    last_message = serialized_messages[-1] if serialized_messages else None
    has_new_message = _has_new_message(item, current_user_id)
    return {
        "id": item.id,
        "org_id": item.org_id,
        "subject": item.subject,
        "content": item.content,
        "reply_content": item.reply_content,
        "priority": item.priority,
        "direction": item.direction,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "replied_at": item.replied_at.isoformat() if item.replied_at else None,
        "closed_at": item.closed_at.isoformat() if item.closed_at else None,
        "last_message_preview": (item.last_message_content or item.reply_content or item.content or "")[:120],
        "last_message_at": (
            item.last_message_at.isoformat()
            if getattr(item, "last_message_at", None)
            else (last_message["created_at"] if last_message else None)
        ),
        "last_sender_user_id": item.last_sender_user_id,
        "has_new_message": has_new_message,
        "message_count": int(getattr(item, "message_count", 0) or len(serialized_messages) or 0),
        "messages": serialized_messages,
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


async def _get_feedback_or_404(db: AsyncSession, feedback_id: str, user: User) -> FeedbackItem:
    result = await db.execute(
        select(FeedbackItem).where(
            FeedbackItem.id == feedback_id,
            or_(FeedbackItem.sender_user_id == user.id, FeedbackItem.recipient_user_id == user.id),
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(404, "反馈记录不存在")
    return item


async def _load_feedback_messages(db: AsyncSession, feedback_id: str) -> list[FeedbackMessage]:
    result = await db.execute(
        select(FeedbackMessage)
        .where(FeedbackMessage.feedback_id == feedback_id)
        .order_by(FeedbackMessage.created_at.asc())
    )
    return result.scalars().all()


def _target_option(
    value: str,
    label: str,
    *,
    kind: str,
    role: str | None = None,
    org_id: str | None = None,
    org_name: str | None = None,
) -> dict:
    return {
        "value": value,
        "label": label,
        "kind": kind,
        "role": role,
        "org_id": org_id,
        "org_name": org_name,
    }


async def _get_user(db: AsyncSession, user_id: str) -> User | None:
    result = await db.execute(
        select(User).options(selectinload(User.organization)).where(User.id == user_id, User.is_active == True)
    )
    return result.scalar_one_or_none()


async def _super_admins(db: AsyncSession, exclude_user_id: str | None = None) -> list[User]:
    query = (
        select(User)
        .options(selectinload(User.organization))
        .where(User.role == "super_admin", User.is_active == True)
        .order_by(User.created_at.asc())
    )
    if exclude_user_id:
        query = query.where(User.id != exclude_user_id)
    result = await db.execute(query)
    return result.scalars().all()


async def _org_admins(db: AsyncSession, org_id: str | None, exclude_user_id: str | None = None) -> list[User]:
    if not org_id:
        return []
    query = (
        select(User)
        .options(selectinload(User.organization))
        .where(User.role == "org_admin", User.org_id == org_id, User.is_active == True)
        .order_by(User.created_at.asc())
    )
    if exclude_user_id:
        query = query.where(User.id != exclude_user_id)
    result = await db.execute(query)
    return result.scalars().all()


async def _org_members(db: AsyncSession, org_id: str | None, exclude_user_id: str | None = None) -> list[User]:
    if not org_id:
        return []
    query = (
        select(User)
        .options(selectinload(User.organization))
        .where(User.org_id == org_id, User.is_active == True, User.role != "super_admin")
        .order_by(User.role.desc(), User.created_at.asc())
    )
    if exclude_user_id:
        query = query.where(User.id != exclude_user_id)
    result = await db.execute(query)
    return result.scalars().all()


def _dedupe_users(items: list[User]) -> list[User]:
    seen = set()
    result = []
    for item in items:
        if item.id in seen:
            continue
        seen.add(item.id)
        result.append(item)
    return result


def _normalize_targets(data: FeedbackCreate) -> list[str]:
    targets: list[str] = []
    if data.target_user_id:
        targets.append(data.target_user_id)
    for item in data.target_user_ids:
        value = (item or "").strip()
        if value:
            targets.append(value)

    seen = set()
    result = []
    for item in targets:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


async def _resolve_recipients(db: AsyncSession, sender: User, raw_targets: list[str]) -> list[User]:
    targets = [(item or "").strip() for item in raw_targets if (item or "").strip()]
    recipients: list[User] = []

    if is_super_admin(sender):
        if not targets:
            raise HTTPException(400, "请选择接收对象")
        for target in targets:
            if target == "group:all-users":
                result = await db.execute(
                    select(User)
                    .options(selectinload(User.organization))
                    .where(User.is_active == True, User.id != sender.id)
                    .order_by(User.role.asc(), User.created_at.asc())
                )
                recipients.extend(result.scalars().all())
                continue
            if target == "group:all-orgs":
                result = await db.execute(
                    select(User)
                    .options(selectinload(User.organization))
                    .where(User.is_active == True, User.id != sender.id, User.org_id.is_not(None))
                    .order_by(User.role.asc(), User.created_at.asc())
                )
                recipients.extend(result.scalars().all())
                continue
            if target == "group:all-org-admins":
                result = await db.execute(
                    select(User)
                    .options(selectinload(User.organization))
                    .where(User.role == "org_admin", User.is_active == True, User.id != sender.id)
                    .order_by(User.created_at.asc())
                )
                recipients.extend(result.scalars().all())
                continue
            if target.startswith("group:org:"):
                org_id = target.split("group:org:", 1)[1]
                recipients.extend(await _org_members(db, org_id, sender.id))
                continue
            recipient = await _get_user(db, target)
            if not recipient or recipient.id == sender.id:
                raise HTTPException(400, "接收对象无效")
            recipients.append(recipient)
        recipients = _dedupe_users(recipients)
        if not recipients:
            raise HTTPException(404, "没有可通知的对象")
        return recipients

    if is_org_admin(sender):
        if not sender.org_id:
            raise HTTPException(400, "当前组织管理员未绑定组织")
        if not targets:
            rows = await _super_admins(db)
            if not rows:
                raise HTTPException(404, "未找到可接收反馈的超级管理员")
            return _dedupe_users(rows)
        for target in targets:
            recipient = await _get_user(db, target)
            if not recipient or recipient.id == sender.id:
                raise HTTPException(400, "接收对象无效")
            if recipient.role == "super_admin":
                recipients.append(recipient)
                continue
            raise HTTPException(403, "组织管理员新建反馈只能提交给超级管理员，成员触达请使用系统通知或直接回复已有反馈")
        recipients = _dedupe_users(recipients)
        if not recipients:
            raise HTTPException(404, "没有可通知的对象")
        return recipients

    if sender.org_id:
        admins = await _org_admins(db, sender.org_id, sender.id)
        if targets:
            allowed_ids = {item.id for item in admins}
            recipients = []
            for target in targets:
                recipient = await _get_user(db, target)
                if not recipient or recipient.id not in allowed_ids:
                    raise HTTPException(403, "组织成员只能反馈给本组织管理员")
                recipients.append(recipient)
            recipients = _dedupe_users(recipients)
            if recipients:
                return recipients
        if admins:
            return _dedupe_users(admins)
        raise HTTPException(404, "本组织暂无可接收反馈的组织管理员")

    if targets:
        for target in targets:
            recipient = await _get_user(db, target)
            if not recipient or recipient.role != "super_admin":
                raise HTTPException(403, "当前角色只能反馈给超级管理员")
            recipients.append(recipient)
        recipients = _dedupe_users(recipients)
        if recipients:
            return recipients
    rows = await _super_admins(db)
    if not rows:
        raise HTTPException(404, "未找到可接收反馈的超级管理员")
    return _dedupe_users(rows)


@router.get("")
async def list_feedback(
    box: str = Query("all", pattern="^(all|inbox|sent)$"),
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = select(FeedbackItem)
    if box == "inbox":
        query = query.where(FeedbackItem.recipient_user_id == user.id)
    elif box == "sent":
        query = query.where(FeedbackItem.sender_user_id == user.id)
    else:
        query = query.where(
            or_(FeedbackItem.sender_user_id == user.id, FeedbackItem.recipient_user_id == user.id)
        )
    if status:
        query = query.where(FeedbackItem.status == status)
    query = query.order_by(FeedbackItem.last_message_at.desc(), FeedbackItem.created_at.desc())
    result = await db.execute(query)
    return [_serialize(item, user.id) for item in result.scalars().all()]


@router.get("/targets")
async def get_feedback_targets(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    options: list[dict] = []
    if is_super_admin(user):
        orgs_result = await db.execute(
            select(Organization).where(Organization.is_active == True).order_by(Organization.created_at.asc())
        )
        orgs = orgs_result.scalars().all()
        options.append(_target_option("group:all-users", "群发给所有人", kind="group_all"))
        options.append(_target_option("group:all-orgs", "群发给所有组织成员", kind="group_all_orgs"))
        options.append(_target_option("group:all-org-admins", "群发给全部组织管理员", kind="group_role", role="org_admin"))
        for org in orgs:
            options.append(
                _target_option(
                    f"group:org:{org.id}",
                    f"群发给组织 · {org.name}",
                    kind="group_org",
                    org_id=org.id,
                    org_name=org.name,
                )
            )
        result = await db.execute(
            select(User)
            .options(selectinload(User.organization))
            .where(User.is_active == True, User.id != user.id)
            .order_by(User.role.asc(), User.created_at.asc())
        )
        for item in result.scalars().all():
            suffix = "超级管理员" if item.role == "super_admin" else "组织管理员" if item.role == "org_admin" else "普通用户"
            label = f"{item.username} · {suffix}"
            if item.organization:
                label += f" · {item.organization.name}"
            options.append(
                _target_option(
                    item.id,
                    label,
                    kind="user",
                    role=item.role,
                    org_id=item.org_id,
                    org_name=item.organization.name if item.organization else None,
                )
            )
    elif is_org_admin(user):
        for item in await _super_admins(db):
            options.append(_target_option(item.id, f"{item.username} · 超级管理员", kind="user", role=item.role))
    elif user.org_id:
        for item in await _org_admins(db, user.org_id, user.id):
            options.append(
                _target_option(
                    item.id,
                    f"{item.username} · 组织管理员",
                    kind="user",
                    role=item.role,
                    org_id=item.org_id,
                    org_name=item.organization.name if item.organization else None,
                )
            )
    else:
        for item in await _super_admins(db):
            options.append(_target_option(item.id, f"{item.username} · 超级管理员", kind="user", role=item.role))
    return options


@router.get("/{feedback_id}")
async def get_feedback_detail(
    feedback_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = await _get_feedback_or_404(db, feedback_id, user)
    _mark_feedback_read(item, user.id)
    await db.flush()
    messages = await _load_feedback_messages(db, feedback_id)
    return _serialize(item, user.id, messages)


@router.post("")
async def create_feedback(
    data: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if is_super_admin(user):
        raise HTTPException(403, "超级管理员无需新建反馈")
    recipients = await _resolve_recipients(db, user, _normalize_targets(data))
    direction = "up"
    if is_super_admin(user):
        direction = "down"
    elif is_org_admin(user) and all(item.role != "super_admin" for item in recipients):
        direction = "down"

    created_items: list[FeedbackItem] = []
    for recipient in recipients:
        created_at = now_shanghai()
        item = FeedbackItem(
            org_id=user.org_id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            recipient_user_id=recipient.id,
            recipient_username=recipient.username,
            recipient_role=recipient.role,
            subject=data.subject.strip(),
            content=data.content.strip(),
            priority=data.priority if data.priority in {"normal", "high", "urgent"} else "normal",
            direction=direction,
            status="open",
            last_message_content=data.content.strip(),
            last_message_at=created_at,
            last_sender_user_id=user.id,
            message_count=1,
            sender_last_read_at=created_at,
            recipient_last_read_at=None,
            created_at=created_at,
        )
        db.add(item)
        created_items.append(item)
    await db.flush()
    for item in created_items:
        db.add(
            FeedbackMessage(
                feedback_id=item.id,
                sender_user_id=user.id,
                sender_username=user.username,
                sender_role=user.role,
                content=data.content.strip(),
                created_at=item.created_at,
            )
        )
    return {
        "created_count": len(created_items),
        "items": [_serialize(item, user.id) for item in created_items],
    }


@router.post("/{feedback_id}/reply")
async def reply_feedback(
    feedback_id: str,
    data: FeedbackReply,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = await _get_feedback_or_404(db, feedback_id, user)
    if item.status == "closed":
        raise HTTPException(400, "该反馈已关闭")

    now = now_shanghai()
    content = data.reply_content.strip()
    db.add(
        FeedbackMessage(
            feedback_id=item.id,
            sender_user_id=user.id,
            sender_username=user.username,
            sender_role=user.role,
            content=content,
            created_at=now,
        )
    )

    item.reply_content = content
    item.replied_at = now
    item.last_message_content = content
    item.last_message_at = now
    item.last_sender_user_id = user.id
    item.message_count = int(getattr(item, "message_count", 0) or 1) + 1
    _mark_feedback_read(item, user.id, now)
    item.status = "closed" if data.close_after_reply else "replied"
    if data.close_after_reply:
        item.closed_at = now
    else:
        item.closed_at = None
    await db.flush()
    messages = await _load_feedback_messages(db, feedback_id)
    return _serialize(item, user.id, messages)


@router.post("/{feedback_id}/close")
async def close_feedback(
    feedback_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = await _get_feedback_or_404(db, feedback_id, user)
    item.status = "closed"
    item.closed_at = now_shanghai()
    _mark_feedback_read(item, user.id)
    await db.flush()
    return {"message": "已关闭"}
