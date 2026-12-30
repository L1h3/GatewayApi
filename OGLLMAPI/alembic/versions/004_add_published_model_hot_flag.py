"""add published model hot flag

Revision ID: 004_add_published_model_hot_flag
Revises: 003_add_limited_sale_fields
Create Date: 2026-04-28
"""
from alembic import op


revision = "004_add_published_model_hot_flag"
down_revision = "003_add_limited_sale_fields"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE published_models ADD COLUMN IF NOT EXISTS is_hot BOOLEAN DEFAULT FALSE")


def downgrade():
    op.drop_column("published_models", "is_hot")
