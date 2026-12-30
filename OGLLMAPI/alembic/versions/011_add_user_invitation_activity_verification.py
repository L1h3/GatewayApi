"""add user invitation activity verification

Revision ID: 011_add_user_invitation_activity_verification
Revises: 010_add_user_invitation_risk_controls
Create Date: 2026-05-15
"""
from alembic import op


revision = "011_add_user_invitation_activity_verification"
down_revision = "010_add_user_invitation_risk_controls"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS release_condition VARCHAR(40)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_release_condition ON user_invite_rewards(release_condition)")


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_user_invite_rewards_release_condition")
