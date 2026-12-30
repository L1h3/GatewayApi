"""add user invitation risk controls

Revision ID: 010_add_user_invitation_risk_controls
Revises: 009_add_user_invitation_rewards
Create Date: 2026-05-15
"""
from alembic import op


revision = "010_add_user_invitation_risk_controls"
down_revision = "009_add_user_invitation_rewards"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS device_fingerprint_hash VARCHAR(128)")
    op.execute("ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS email_domain VARCHAR(120)")
    op.execute("ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS risk_score INTEGER DEFAULT 0")
    op.execute("ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS risk_level VARCHAR(20) DEFAULT 'normal'")
    op.execute("ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS risk_reasons TEXT")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_device_fingerprint_hash ON user_invite_relations(device_fingerprint_hash)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_email_domain ON user_invite_relations(email_domain)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_risk_score ON user_invite_relations(risk_score)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_risk_level ON user_invite_relations(risk_level)")

    op.execute("ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS available_at TIMESTAMP")
    op.execute("ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS release_condition VARCHAR(40)")
    op.execute("ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS blocked_reason TEXT")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_available_at ON user_invite_rewards(available_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_release_condition ON user_invite_rewards(release_condition)")

    op.execute(
        """
        UPDATE system_configs
        SET value = '5'
        WHERE key = 'user_invite_daily_reward_limit'
          AND (value IS NULL OR btrim(value) = '' OR value = '0')
        """
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_user_invite_rewards_available_at")
    op.execute("DROP INDEX IF EXISTS ix_user_invite_rewards_release_condition")
    op.execute("DROP INDEX IF EXISTS ix_user_invite_relations_risk_level")
    op.execute("DROP INDEX IF EXISTS ix_user_invite_relations_risk_score")
    op.execute("DROP INDEX IF EXISTS ix_user_invite_relations_email_domain")
    op.execute("DROP INDEX IF EXISTS ix_user_invite_relations_device_fingerprint_hash")
