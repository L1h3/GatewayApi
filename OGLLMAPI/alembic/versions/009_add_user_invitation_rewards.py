"""add user invitation rewards

Revision ID: 009_add_user_invitation_rewards
Revises: 008_add_distribution_payout_fields
Create Date: 2026-05-14
"""
from alembic import op


revision = "009_add_user_invitation_rewards"
down_revision = "008_add_distribution_payout_fields"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_invite_codes (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            invite_code VARCHAR(32) NOT NULL UNIQUE,
            status VARCHAR(20) DEFAULT 'active',
            created_at TIMESTAMP,
            updated_at TIMESTAMP,
            last_used_at TIMESTAMP
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_codes_user_id ON user_invite_codes(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_codes_invite_code ON user_invite_codes(invite_code)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_codes_status ON user_invite_codes(status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_codes_created_at ON user_invite_codes(created_at)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_invite_relations (
            id VARCHAR(36) PRIMARY KEY,
            inviter_user_id VARCHAR(36) NOT NULL REFERENCES users(id),
            invitee_user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            invite_code_id VARCHAR(36) NOT NULL REFERENCES user_invite_codes(id),
            invite_code_snapshot VARCHAR(32) NOT NULL,
            status VARCHAR(20) DEFAULT 'valid',
            registered_at TIMESTAMP,
            client_ip VARCHAR(64),
            user_agent VARCHAR(500),
            device_fingerprint_hash VARCHAR(128),
            email_domain VARCHAR(120),
            risk_score INTEGER DEFAULT 0,
            risk_level VARCHAR(20) DEFAULT 'normal',
            risk_reasons TEXT,
            created_at TIMESTAMP
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_inviter_user_id ON user_invite_relations(inviter_user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_invitee_user_id ON user_invite_relations(invitee_user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_invite_code_id ON user_invite_relations(invite_code_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_status ON user_invite_relations(status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_device_fingerprint_hash ON user_invite_relations(device_fingerprint_hash)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_email_domain ON user_invite_relations(email_domain)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_risk_score ON user_invite_relations(risk_score)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_risk_level ON user_invite_relations(risk_level)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_registered_at ON user_invite_relations(registered_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_relations_created_at ON user_invite_relations(created_at)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_invite_rewards (
            id VARCHAR(36) PRIMARY KEY,
            relation_id VARCHAR(36) NOT NULL UNIQUE REFERENCES user_invite_relations(id) ON DELETE CASCADE,
            inviter_user_id VARCHAR(36) NOT NULL REFERENCES users(id),
            invitee_user_id VARCHAR(36) NOT NULL REFERENCES users(id),
            trigger_type VARCHAR(40) DEFAULT 'register_success',
            amount_snapshot DOUBLE PRECISION DEFAULT 0.0,
            status VARCHAR(20) DEFAULT 'applied',
            balance_adjustment_id VARCHAR(36) REFERENCES balance_adjustments(id),
            revoke_adjustment_id VARCHAR(36) REFERENCES balance_adjustments(id),
            applied_at TIMESTAMP,
            available_at TIMESTAMP,
            release_condition VARCHAR(40),
            blocked_reason TEXT,
            revoked_at TIMESTAMP,
            revoke_reason TEXT,
            created_at TIMESTAMP
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_relation_id ON user_invite_rewards(relation_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_inviter_user_id ON user_invite_rewards(inviter_user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_invitee_user_id ON user_invite_rewards(invitee_user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_trigger_type ON user_invite_rewards(trigger_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_status ON user_invite_rewards(status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_applied_at ON user_invite_rewards(applied_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_available_at ON user_invite_rewards(available_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_release_condition ON user_invite_rewards(release_condition)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_created_at ON user_invite_rewards(created_at)")


def downgrade():
    op.execute("DROP TABLE IF EXISTS user_invite_rewards")
    op.execute("DROP TABLE IF EXISTS user_invite_relations")
    op.execute("DROP TABLE IF EXISTS user_invite_codes")
