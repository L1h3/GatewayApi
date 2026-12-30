"""add distribution tables

Revision ID: 005_add_distribution_tables
Revises: 004_add_published_model_hot_flag
Create Date: 2026-05-06
"""
from alembic import op


revision = "005_add_distribution_tables"
down_revision = "004_add_published_model_hot_flag"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE IF NOT EXISTS distribution_sources (
        id VARCHAR(36) PRIMARY KEY,
        type VARCHAR(30) NOT NULL,
        name VARCHAR(100) NOT NULL,
        contact_name VARCHAR(100),
        contact_phone VARCHAR(50),
        contact_email VARCHAR(100),
        commission_rate DOUBLE PRECISION,
        status VARCHAR(20) DEFAULT 'active',
        remark TEXT,
        created_by VARCHAR(50),
        created_at TIMESTAMP,
        updated_at TIMESTAMP
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_sources_type ON distribution_sources(type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_sources_status ON distribution_sources(status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_sources_name ON distribution_sources(name)")

    op.execute("""
    CREATE TABLE IF NOT EXISTS distribution_codes (
        id VARCHAR(36) PRIMARY KEY,
        source_id VARCHAR(36) NOT NULL REFERENCES distribution_sources(id) ON DELETE CASCADE,
        ref_code VARCHAR(32) NOT NULL UNIQUE,
        status VARCHAR(20) DEFAULT 'active',
        landing_path VARCHAR(200) DEFAULT '/#/login?mode=register',
        created_by VARCHAR(50),
        created_at TIMESTAMP,
        last_used_at TIMESTAMP
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_codes_source_id ON distribution_codes(source_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_codes_ref_code ON distribution_codes(ref_code)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_codes_status ON distribution_codes(status)")

    op.execute("""
    CREATE TABLE IF NOT EXISTS user_attributions (
        id VARCHAR(36) PRIMARY KEY,
        user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        current_source_id VARCHAR(36) NOT NULL REFERENCES distribution_sources(id),
        current_code_id VARCHAR(36) REFERENCES distribution_codes(id),
        first_source_id VARCHAR(36) NOT NULL REFERENCES distribution_sources(id),
        first_code_id VARCHAR(36) REFERENCES distribution_codes(id),
        bound_at TIMESTAMP,
        current_effective_from TIMESTAMP,
        bind_type VARCHAR(30) DEFAULT 'auto_register',
        remark TEXT,
        updated_by VARCHAR(50),
        updated_at TIMESTAMP
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_attributions_user_id ON user_attributions(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_attributions_current_source_id ON user_attributions(current_source_id)")

    op.execute("""
    CREATE TABLE IF NOT EXISTS user_attribution_histories (
        id VARCHAR(36) PRIMARY KEY,
        user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        old_source_id VARCHAR(36) REFERENCES distribution_sources(id),
        old_code_id VARCHAR(36) REFERENCES distribution_codes(id),
        new_source_id VARCHAR(36) NOT NULL REFERENCES distribution_sources(id),
        new_code_id VARCHAR(36) REFERENCES distribution_codes(id),
        change_type VARCHAR(30) NOT NULL,
        effective_from TIMESTAMP,
        operator VARCHAR(50),
        reason TEXT,
        created_at TIMESTAMP
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_attribution_histories_user_id ON user_attribution_histories(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_attribution_histories_new_source_id ON user_attribution_histories(new_source_id)")

    op.execute("""
    CREATE TABLE IF NOT EXISTS user_non_commissionable_credits (
        id VARCHAR(36) PRIMARY KEY,
        user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        amount_total DOUBLE PRECISION NOT NULL,
        amount_remaining DOUBLE PRECISION NOT NULL,
        source_type VARCHAR(30) NOT NULL,
        source_id VARCHAR(100),
        created_at TIMESTAMP
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_non_commissionable_credits_user_id ON user_non_commissionable_credits(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_user_non_commissionable_credits_amount_remaining ON user_non_commissionable_credits(amount_remaining)")

    op.execute("""
    CREATE TABLE IF NOT EXISTS distribution_settlements (
        id VARCHAR(36) PRIMARY KEY,
        source_id VARCHAR(36) NOT NULL REFERENCES distribution_sources(id),
        period VARCHAR(7) NOT NULL,
        revenue_amount DOUBLE PRECISION DEFAULT 0.0,
        commission_rate DOUBLE PRECISION DEFAULT 0.0,
        commission_amount DOUBLE PRECISION DEFAULT 0.0,
        adjustment_amount DOUBLE PRECISION DEFAULT 0.0,
        final_amount DOUBLE PRECISION DEFAULT 0.0,
        status VARCHAR(20) DEFAULT 'draft',
        generated_by VARCHAR(50),
        confirmed_by VARCHAR(50),
        paid_by VARCHAR(50),
        generated_at TIMESTAMP,
        confirmed_at TIMESTAMP,
        paid_at TIMESTAMP,
        remark TEXT
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlements_source_id ON distribution_settlements(source_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlements_period ON distribution_settlements(period)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlements_status ON distribution_settlements(status)")
    op.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS uq_distribution_settlement_source_period_open
    ON distribution_settlements(source_id, period)
    WHERE status <> 'void'
    """)

    op.execute("""
    CREATE TABLE IF NOT EXISTS distribution_revenue_events (
        id VARCHAR(36) PRIMARY KEY,
        source_id VARCHAR(36) NOT NULL REFERENCES distribution_sources(id),
        code_id VARCHAR(36) REFERENCES distribution_codes(id),
        user_id VARCHAR(36) NOT NULL REFERENCES users(id),
        event_type VARCHAR(40) NOT NULL,
        business_table VARCHAR(60) NOT NULL,
        business_id VARCHAR(100) NOT NULL,
        reference_no VARCHAR(120),
        gross_amount DOUBLE PRECISION DEFAULT 0.0,
        excluded_amount DOUBLE PRECISION DEFAULT 0.0,
        commissionable_amount DOUBLE PRECISION DEFAULT 0.0,
        source_type_snapshot VARCHAR(30) NOT NULL,
        commission_rate_snapshot DOUBLE PRECISION DEFAULT 0.0,
        commission_amount_snapshot DOUBLE PRECISION DEFAULT 0.0,
        occurred_at TIMESTAMP,
        settlement_id VARCHAR(36) REFERENCES distribution_settlements(id),
        status VARCHAR(20) DEFAULT 'active',
        created_at TIMESTAMP,
        CONSTRAINT uq_distribution_revenue_business_event UNIQUE (business_table, business_id, event_type)
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_revenue_events_source_id ON distribution_revenue_events(source_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_revenue_events_user_id ON distribution_revenue_events(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_revenue_events_event_type ON distribution_revenue_events(event_type)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_revenue_events_occurred_at ON distribution_revenue_events(occurred_at)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_revenue_events_settlement_id ON distribution_revenue_events(settlement_id)")

    op.execute("""
    CREATE TABLE IF NOT EXISTS distribution_settlement_lines (
        id VARCHAR(36) PRIMARY KEY,
        settlement_id VARCHAR(36) NOT NULL REFERENCES distribution_settlements(id) ON DELETE CASCADE,
        revenue_event_id VARCHAR(36) NOT NULL REFERENCES distribution_revenue_events(id),
        event_type VARCHAR(40) NOT NULL,
        user_id VARCHAR(36) NOT NULL,
        reference_no VARCHAR(120),
        commissionable_amount DOUBLE PRECISION DEFAULT 0.0,
        commission_rate DOUBLE PRECISION DEFAULT 0.0,
        commission_amount DOUBLE PRECISION DEFAULT 0.0,
        occurred_at TIMESTAMP NOT NULL
    )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlement_lines_settlement_id ON distribution_settlement_lines(settlement_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_distribution_settlement_lines_revenue_event_id ON distribution_settlement_lines(revenue_event_id)")


def downgrade():
    op.execute("DROP TABLE IF EXISTS distribution_settlement_lines")
    op.execute("DROP TABLE IF EXISTS distribution_revenue_events")
    op.execute("DROP TABLE IF EXISTS distribution_settlements")
    op.execute("DROP TABLE IF EXISTS user_non_commissionable_credits")
    op.execute("DROP TABLE IF EXISTS user_attribution_histories")
    op.execute("DROP TABLE IF EXISTS user_attributions")
    op.execute("DROP TABLE IF EXISTS distribution_codes")
    op.execute("DROP TABLE IF EXISTS distribution_sources")
