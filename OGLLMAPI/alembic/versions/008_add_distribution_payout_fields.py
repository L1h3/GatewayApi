"""add distribution payout fields

Revision ID: 008_add_distribution_payout_fields
Revises: 007_add_distribution_user_roles
Create Date: 2026-05-13
"""
from alembic import op


revision = "008_add_distribution_payout_fields"
down_revision = "007_add_distribution_user_roles"
branch_labels = None
depends_on = None


def upgrade():
    source_columns = [
        "payout_recipient_type VARCHAR(20)",
        "payout_recipient_name VARCHAR(120)",
        "payout_account_type VARCHAR(20)",
        "payout_bank_name VARCHAR(120)",
        "payout_account_no VARCHAR(120)",
        "payout_tax_id VARCHAR(100)",
        "payout_identity_type VARCHAR(30)",
        "payout_identity_no VARCHAR(120)",
        "payout_identity_verified BOOLEAN DEFAULT FALSE",
        "invoice_required BOOLEAN DEFAULT FALSE",
        "payout_note TEXT",
    ]
    for column in source_columns:
        op.execute(f"ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS {column}")

    settlement_columns = [
        "carry_in_amount DOUBLE PRECISION DEFAULT 0.0",
        "carry_out_amount DOUBLE PRECISION DEFAULT 0.0",
        "payable_amount DOUBLE PRECISION DEFAULT 0.0",
        "minimum_payout_amount DOUBLE PRECISION DEFAULT 100.0",
        "carried_from_settlement_id VARCHAR(36)",
        "carried_to_settlement_id VARCHAR(36)",
        "tax_withholding_amount DOUBLE PRECISION DEFAULT 0.0",
        "suggested_tax_amount DOUBLE PRECISION DEFAULT 0.0",
        "tax_policy VARCHAR(30)",
        "tax_status VARCHAR(20) DEFAULT 'pending'",
        "tax_confirmed_by VARCHAR(50)",
        "tax_confirmed_at TIMESTAMP",
        "actual_paid_amount DOUBLE PRECISION DEFAULT 0.0",
        "payment_method VARCHAR(30)",
        "payment_reference_no VARCHAR(120)",
        "payment_remark TEXT",
        "invoice_status VARCHAR(20) DEFAULT 'pending'",
        "invoice_no VARCHAR(120)",
        "invoice_remark TEXT",
    ]
    for column in settlement_columns:
        op.execute(f"ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS {column}")
    op.execute("UPDATE distribution_settlements SET payable_amount = COALESCE(final_amount, 0.0) WHERE COALESCE(payable_amount, 0.0) = 0.0")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlements_carried_from_settlement_id ON distribution_settlements(carried_from_settlement_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlements_carried_to_settlement_id ON distribution_settlements(carried_to_settlement_id)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS distribution_settlement_attachments (
            id VARCHAR(36) PRIMARY KEY,
            settlement_id VARCHAR(36) NOT NULL REFERENCES distribution_settlements(id) ON DELETE CASCADE,
            attachment_type VARCHAR(30) NOT NULL,
            file_name VARCHAR(255) NOT NULL,
            storage_path VARCHAR(500) NOT NULL,
            content_type VARCHAR(100),
            file_size INTEGER DEFAULT 0,
            uploaded_by VARCHAR(50),
            uploaded_at TIMESTAMP,
            remark TEXT
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlement_attachments_settlement_id ON distribution_settlement_attachments(settlement_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlement_attachments_attachment_type ON distribution_settlement_attachments(attachment_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlement_attachments_uploaded_at ON distribution_settlement_attachments(uploaded_at)")


def downgrade():
    op.execute("DROP TABLE IF EXISTS distribution_settlement_attachments")
    for index_name in (
        "ix_distribution_settlements_carried_from_settlement_id",
        "ix_distribution_settlements_carried_to_settlement_id",
    ):
        op.execute(f"DROP INDEX IF EXISTS {index_name}")
    for column in (
        "invoice_remark",
        "invoice_no",
        "invoice_status",
        "payment_remark",
        "payment_reference_no",
        "payment_method",
        "actual_paid_amount",
        "tax_confirmed_at",
        "tax_confirmed_by",
        "tax_status",
        "tax_policy",
        "suggested_tax_amount",
        "tax_withholding_amount",
        "carried_to_settlement_id",
        "carried_from_settlement_id",
        "minimum_payout_amount",
        "payable_amount",
        "carry_out_amount",
        "carry_in_amount",
    ):
        op.execute(f"ALTER TABLE distribution_settlements DROP COLUMN IF EXISTS {column}")
    for column in (
        "payout_note",
        "invoice_required",
        "payout_identity_verified",
        "payout_identity_no",
        "payout_identity_type",
        "payout_tax_id",
        "payout_account_no",
        "payout_bank_name",
        "payout_account_type",
        "payout_recipient_name",
        "payout_recipient_type",
    ):
        op.execute(f"ALTER TABLE distribution_sources DROP COLUMN IF EXISTS {column}")
