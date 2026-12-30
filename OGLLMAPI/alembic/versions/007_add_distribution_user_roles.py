"""add distribution user roles

Revision ID: 007_add_distribution_user_roles
Revises: 006_add_distribution_commission_caps
Create Date: 2026-05-13
"""
from alembic import op


revision = "007_add_distribution_user_roles"
down_revision = "006_add_distribution_commission_caps"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS distribution_role VARCHAR(40)")
    op.execute("ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS owner_user_id VARCHAR(36) REFERENCES users(id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_users_distribution_role ON users(distribution_role)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_sources_owner_user_id ON distribution_sources(owner_user_id)")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS distribution_user_roles (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role_code VARCHAR(40) NOT NULL,
            source_id VARCHAR(36) REFERENCES distribution_sources(id) ON DELETE CASCADE,
            source_type VARCHAR(30),
            status VARCHAR(20) DEFAULT 'active',
            created_by VARCHAR(50),
            created_at TIMESTAMP,
            updated_at TIMESTAMP,
            CONSTRAINT uq_distribution_user_role_scope UNIQUE (user_id, role_code, source_id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_user_roles_user_id ON distribution_user_roles(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_user_roles_role_code ON distribution_user_roles(role_code)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_user_roles_source_id ON distribution_user_roles(source_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_user_roles_source_type ON distribution_user_roles(source_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_user_roles_status ON distribution_user_roles(status)")


def downgrade():
    op.execute("DROP TABLE IF EXISTS distribution_user_roles")
    op.execute("DROP INDEX IF EXISTS ix_distribution_sources_owner_user_id")
    op.execute("DROP INDEX IF EXISTS ix_users_distribution_role")
    op.execute("ALTER TABLE distribution_sources DROP COLUMN IF EXISTS owner_user_id")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS distribution_role")
