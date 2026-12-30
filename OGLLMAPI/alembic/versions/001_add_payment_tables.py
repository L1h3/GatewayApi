"""add payment and recharge_records tables

Revision ID: 001_add_payment_tables
Revises:
Create Date: 2026-03-25
"""
from alembic import op
import sqlalchemy as sa

revision = "001_add_payment_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "payments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("order_no", sa.String(64), unique=True, nullable=False, index=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("amount", sa.Float, nullable=False, comment="支付金额(元)"),
        sa.Column("payment_method", sa.String(20), nullable=False, comment="wechat/alipay"),
        sa.Column("status", sa.String(20), server_default="pending", comment="pending/paid/failed/refunded"),
        sa.Column("qr_code_url", sa.Text, nullable=True, comment="支付二维码URL"),
        sa.Column("trade_no", sa.String(100), unique=True, nullable=True, comment="第三方交易号"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime, nullable=True),
    )

    op.create_table(
        "recharge_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("payment_id", sa.String(36), sa.ForeignKey("payments.id"), nullable=True),
        sa.Column("amount", sa.Float, nullable=False, comment="充值金额"),
        sa.Column("type", sa.String(20), server_default="payment", comment="payment=在线支付, manual=手动充值"),
        sa.Column("operator", sa.String(50), nullable=True, comment="操作人(手动充值时)"),
        sa.Column("remark", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("recharge_records")
    op.drop_table("payments")
