"""dedupe channel_models and add unique index

同一渠道曾因多实例并发同步产生 (channel_id, upstream_model, model_name)
完全相同的重复行；运行时按 (channel_id, upstream_model) 查询单行的记账
逻辑会因此抛 MultipleResultsFound，炸断正在输出的流式响应。

Revision ID: 013_channel_models_dedupe_unique
Revises: 012_add_alert_events
Create Date: 2026-10-21
"""
from alembic import op


revision = "013_channel_models_dedupe_unique"
down_revision = "012_add_alert_events"
branch_labels = None
depends_on = None


DEDUPE_SQL = """
DELETE FROM channel_models
WHERE id IN (
    SELECT id FROM (
        SELECT id,
               row_number() OVER (
                   PARTITION BY channel_id, upstream_model, model_name
                   ORDER BY tested_at DESC NULLS LAST, id
               ) AS rn
        FROM channel_models
    ) t
    WHERE rn > 1
)
"""


def upgrade():
    # 幂等：重复行清完后再建唯一索引，重复执行无副作用。
    # 不对 (channel_id, upstream_model) 加唯一：同一上游模型允许派生多个
    # SKU 规格（如 viduq3-pro 的 540p/720p），三列组合才是重复行的定义。
    op.execute(DEDUPE_SQL)
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_channel_models_channel_upstream_name "
        "ON channel_models(channel_id, upstream_model, model_name)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS uq_channel_models_channel_upstream_name")
