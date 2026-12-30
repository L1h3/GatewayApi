import uuid
from datetime import datetime, timezone

from sqlalchemy import String, DateTime, Float, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from zoneinfo import ZoneInfo

def _now_shanghai():
    return datetime.now(tz=ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)



class ReconciliationIssue(Base):
    __tablename__ = "reconciliation_issues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    issue_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    issue_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True, index=True)
    severity: Mapped[str] = mapped_column(String(20), default="warning", index=True)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True, comment="open/processing/resolved/ignored")

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)

    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    channel_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    actor_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    charge_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    profit_amount: Mapped[float | None] = mapped_column(Float, nullable=True)

    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    handling_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    handled_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    first_detected_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), index=True)
    last_detected_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai())
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: _now_shanghai(), onupdate=lambda: _now_shanghai())
