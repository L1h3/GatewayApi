"""add distribution commission caps

Revision ID: 006_add_distribution_commission_caps
Revises: 005_add_distribution_tables
Create Date: 2026-05-07
"""
from alembic import op


revision = "006_add_distribution_commission_caps"
down_revision = "005_add_distribution_tables"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "ALTER TABLE published_models "
        "ADD COLUMN IF NOT EXISTS distribution_commission_cap_rate DOUBLE PRECISION"
    )
    op.execute("ALTER TABLE published_models ALTER COLUMN distribution_commission_cap_rate DROP DEFAULT")
    op.execute(
        "ALTER TABLE distribution_revenue_events "
        "ADD COLUMN IF NOT EXISTS source_commission_rate_snapshot DOUBLE PRECISION DEFAULT 0.0"
    )
    op.execute(
        "ALTER TABLE distribution_revenue_events "
        "ADD COLUMN IF NOT EXISTS model_commission_cap_rate_snapshot DOUBLE PRECISION DEFAULT 0.0"
    )
    op.execute(
        "ALTER TABLE distribution_revenue_events "
        "ADD COLUMN IF NOT EXISTS runtime_margin_rate_snapshot DOUBLE PRECISION DEFAULT 0.0"
    )
    op.execute(
        """
        UPDATE published_models
        SET distribution_commission_cap_rate = CASE
          WHEN pricing_mode = 'request' THEN
            CASE
              WHEN COALESCE(sale_per_request, 0) > 0 AND COALESCE(cost_per_request, 0) > 0
              THEN GREATEST(0.0, LEAST(1.0, (sale_per_request - cost_per_request) / sale_per_request))
              ELSE 0.0
            END
          WHEN pricing_mode IN ('second', 'tiered_second') THEN
            CASE
              WHEN COALESCE(sale_per_second, 0) > 0 AND COALESCE(cost_per_second, 0) > 0
              THEN GREATEST(0.0, LEAST(1.0, (sale_per_second - cost_per_second) / sale_per_second))
              ELSE 0.0
            END
          ELSE
            CASE
              WHEN (
                COALESCE(sale_input, 0) > 0 OR COALESCE(sale_output, 0) > 0
                OR COALESCE(sale_cache_creation, 0) > 0 OR COALESCE(sale_cache_read, 0) > 0
              ) THEN LEAST(
                CASE
                  WHEN COALESCE(sale_input, 0) > 0 AND COALESCE(cost_input, 0) > 0
                  THEN GREATEST(0.0, LEAST(1.0, (sale_input - cost_input) / sale_input))
                  WHEN COALESCE(sale_input, 0) > 0 THEN 0.0
                  ELSE 1.0
                END,
                CASE
                  WHEN COALESCE(sale_output, 0) > 0 AND COALESCE(cost_output, 0) > 0
                  THEN GREATEST(0.0, LEAST(1.0, (sale_output - cost_output) / sale_output))
                  WHEN COALESCE(sale_output, 0) > 0 THEN 0.0
                  ELSE 1.0
                END,
                CASE
                  WHEN COALESCE(sale_cache_creation, 0) > 0 AND COALESCE(cost_cache_creation, 0) > 0
                  THEN GREATEST(0.0, LEAST(1.0, (sale_cache_creation - cost_cache_creation) / sale_cache_creation))
                  WHEN COALESCE(sale_cache_creation, 0) > 0 THEN 0.0
                  ELSE 1.0
                END,
                CASE
                  WHEN COALESCE(sale_cache_read, 0) > 0 AND COALESCE(cost_cache_read, 0) > 0
                  THEN GREATEST(0.0, LEAST(1.0, (sale_cache_read - cost_cache_read) / sale_cache_read))
                  WHEN COALESCE(sale_cache_read, 0) > 0 THEN 0.0
                  ELSE 1.0
                END
              )
              ELSE 0.0
            END
        END
        WHERE distribution_commission_cap_rate IS NULL
        """
    )
    op.execute(
        """
        UPDATE distribution_revenue_events
        SET
          source_commission_rate_snapshot = COALESCE(NULLIF(source_commission_rate_snapshot, 0.0), commission_rate_snapshot, 0.0),
          model_commission_cap_rate_snapshot = COALESCE(NULLIF(model_commission_cap_rate_snapshot, 0.0), commission_rate_snapshot, 0.0),
          runtime_margin_rate_snapshot = COALESCE(NULLIF(runtime_margin_rate_snapshot, 0.0), commission_rate_snapshot, 0.0)
        WHERE commission_rate_snapshot IS NOT NULL
        """
    )


def downgrade():
    op.execute("ALTER TABLE distribution_revenue_events DROP COLUMN IF EXISTS runtime_margin_rate_snapshot")
    op.execute("ALTER TABLE distribution_revenue_events DROP COLUMN IF EXISTS model_commission_cap_rate_snapshot")
    op.execute("ALTER TABLE distribution_revenue_events DROP COLUMN IF EXISTS source_commission_rate_snapshot")
    op.execute("ALTER TABLE published_models DROP COLUMN IF EXISTS distribution_commission_cap_rate")
