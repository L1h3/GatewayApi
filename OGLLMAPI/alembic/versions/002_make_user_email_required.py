"""make user email required

Revision ID: 002_make_user_email_required
Revises: 001_add_payment_tables
Create Date: 2026-04-23
"""
from alembic import op


revision = "002_make_user_email_required"
down_revision = "001_add_payment_tables"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "UPDATE users SET email = 'user-' || id || '@local.invalid' "
        "WHERE email IS NULL OR btrim(email) = ''"
    )
    op.execute("ALTER TABLE users ALTER COLUMN email SET NOT NULL")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users(email)")


def downgrade():
    op.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL")
