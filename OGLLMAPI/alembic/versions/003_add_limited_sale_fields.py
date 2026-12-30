"""add limited sale fields to published models

Revision ID: 003_add_limited_sale_fields
Revises: 002_make_user_email_required
Create Date: 2026-04-27
"""
from alembic import op


revision = "003_add_limited_sale_fields"
down_revision = "002_make_user_email_required"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_enabled BOOLEAN DEFAULT FALSE")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_starts_at TIMESTAMP")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_ends_at TIMESTAMP")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_input DOUBLE PRECISION DEFAULT 0.0")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_output DOUBLE PRECISION DEFAULT 0.0")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_cache_creation DOUBLE PRECISION DEFAULT 0.0")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_cache_read DOUBLE PRECISION DEFAULT 0.0")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_per_request DOUBLE PRECISION DEFAULT 0.0")
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_per_second DOUBLE PRECISION DEFAULT 0.0")


def downgrade():
    op.drop_column("published_models", "limited_sale_per_second")
    op.drop_column("published_models", "limited_sale_per_request")
    op.drop_column("published_models", "limited_sale_cache_read")
    op.drop_column("published_models", "limited_sale_cache_creation")
    op.drop_column("published_models", "limited_sale_output")
    op.drop_column("published_models", "limited_sale_input")
    op.drop_column("published_models", "limited_sale_ends_at")
    op.drop_column("published_models", "limited_sale_starts_at")
    op.drop_column("published_models", "limited_sale_enabled")
