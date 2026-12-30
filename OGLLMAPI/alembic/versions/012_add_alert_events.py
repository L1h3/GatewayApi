"""add alert events

Revision ID: 012_add_alert_events
Revises: 011_add_user_invitation_activity_verification
Create Date: 2026-08-05
"""
from alembic import op


revision = "012_add_alert_events"
down_revision = "011_add_user_invitation_activity_verification"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_events (
            id VARCHAR(36) PRIMARY KEY,
            event_key VARCHAR(240) NOT NULL UNIQUE,
            source_type VARCHAR(30),
            category VARCHAR(40) NOT NULL,
            event_type VARCHAR(80) NOT NULL,
            level VARCHAR(20),
            status VARCHAR(20),
            title VARCHAR(240) NOT NULL,
            detail TEXT,
            resource_type VARCHAR(50),
            resource_id VARCHAR(100),
            resource_name VARCHAR(200),
            rule_id VARCHAR(36),
            metric VARCHAR(50),
            metric_value DOUBLE PRECISION,
            threshold DOUBLE PRECISION,
            trigger_count INTEGER,
            payload_json TEXT,
            first_triggered_at TIMESTAMP,
            last_triggered_at TIMESTAMP,
            resolved_at TIMESTAMP,
            created_at TIMESTAMP,
            updated_at TIMESTAMP
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_event_key ON alert_events(event_key)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_source_type ON alert_events(source_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_category ON alert_events(category)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_event_type ON alert_events(event_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_level ON alert_events(level)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_status ON alert_events(status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_resource_type ON alert_events(resource_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_resource_id ON alert_events(resource_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_rule_id ON alert_events(rule_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_first_triggered_at ON alert_events(first_triggered_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_events_last_triggered_at ON alert_events(last_triggered_at)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_notifications (
            id VARCHAR(36) PRIMARY KEY,
            alert_event_id VARCHAR(36),
            dedup_key VARCHAR(240),
            title VARCHAR(240) NOT NULL,
            channel_type VARCHAR(40) NOT NULL,
            status VARCHAR(30) NOT NULL,
            error_message TEXT,
            response_status INTEGER,
            created_at TIMESTAMP
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_notifications_alert_event_id ON alert_notifications(alert_event_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_notifications_dedup_key ON alert_notifications(dedup_key)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_notifications_channel_type ON alert_notifications(channel_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_notifications_status ON alert_notifications(status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_alert_notifications_created_at ON alert_notifications(created_at)")


def downgrade():
    op.execute("DROP TABLE IF EXISTS alert_notifications")
    op.execute("DROP TABLE IF EXISTS alert_events")
