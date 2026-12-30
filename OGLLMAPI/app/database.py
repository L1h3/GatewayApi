import asyncio
import logging
import time

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings

settings = get_settings()
MIGRATION_ADVISORY_LOCK_KEY = 9172026050601
MIGRATION_ADVISORY_LOCK_CLASS_ID = (MIGRATION_ADVISORY_LOCK_KEY >> 32) & 0xFFFFFFFF
MIGRATION_ADVISORY_LOCK_OBJ_ID = MIGRATION_ADVISORY_LOCK_KEY & 0xFFFFFFFF


def _milliseconds(seconds: float) -> int:
    try:
        return max(0, int(float(seconds) * 1000))
    except (TypeError, ValueError):
        return 0


engine_options = {
    "echo": False,
    "pool_size": settings.DB_POOL_SIZE,
    "max_overflow": settings.DB_MAX_OVERFLOW,
    "pool_timeout": settings.DB_POOL_TIMEOUT,
    "pool_recycle": settings.DB_POOL_RECYCLE_SECONDS,
    "pool_pre_ping": True,
}
if settings.DATABASE_URL.startswith("postgresql+asyncpg://"):
    engine_options["connect_args"] = {
        "timeout": settings.DB_CONNECT_TIMEOUT_SECONDS,
    }

engine = create_async_engine(settings.DATABASE_URL, **engine_options)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def _acquire_postgresql_migration_lock(
    conn,
    *,
    timeout_seconds: float,
    retry_seconds: float,
) -> None:
    from sqlalchemy import text as sa_text

    migration_log = logging.getLogger(__name__)
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    retry_seconds = max(0.1, retry_seconds)

    while True:
        advisory_lock = await conn.execute(
            sa_text("SELECT pg_try_advisory_xact_lock(:lock_key)"),
            {"lock_key": MIGRATION_ADVISORY_LOCK_KEY},
        )
        if advisory_lock.scalar():
            return

        if time.monotonic() >= deadline:
            raise RuntimeError("Another database migration is already running")

        migration_log.warning(
            "Another database migration is already running; waiting %.1fs before retry",
            retry_seconds,
        )
        await asyncio.sleep(retry_seconds)


async def init_db():
    async with engine.connect() as conn:
        from sqlalchemy import text as sa_text
        migration_log = logging.getLogger(__name__)

        if conn.dialect.name == "postgresql":
            lock_timeout_ms = _milliseconds(settings.DB_MIGRATION_LOCK_TIMEOUT_SECONDS)
            statement_timeout_ms = _milliseconds(settings.DB_MIGRATION_STATEMENT_TIMEOUT_SECONDS)
            idle_tx_timeout_ms = _milliseconds(settings.DB_MIGRATION_IDLE_TX_TIMEOUT_SECONDS)
            await conn.execute(sa_text("SET application_name = 'ogllmapi-migration'"))
            if lock_timeout_ms:
                await conn.execute(sa_text(f"SET lock_timeout = '{lock_timeout_ms}ms'"))
            if statement_timeout_ms:
                await conn.execute(sa_text(f"SET statement_timeout = '{statement_timeout_ms}ms'"))
            if idle_tx_timeout_ms:
                await conn.execute(
                    sa_text(f"SET idle_in_transaction_session_timeout = '{idle_tx_timeout_ms}ms'")
                )
            migration_log.info(
                "PostgreSQL migration timeouts configured: lock=%sms statement=%sms idle_tx=%sms",
                lock_timeout_ms,
                statement_timeout_ms,
                idle_tx_timeout_ms,
            )
            await _acquire_postgresql_migration_lock(
                conn,
                timeout_seconds=settings.DB_MIGRATION_ADVISORY_LOCK_WAIT_SECONDS,
                retry_seconds=settings.DB_MIGRATION_ADVISORY_LOCK_RETRY_SECONDS,
            )

        if settings.RUN_METADATA_CREATE_ALL:
            migration_log.info("Running SQLAlchemy metadata create_all")
            await conn.run_sync(Base.metadata.create_all)
            migration_log.info("SQLAlchemy metadata create_all completed")
        else:
            migration_log.info("Skipping SQLAlchemy metadata create_all")

        # Core catalog/admin tables are read by many pages with ORM full-row
        # selects. These columns must exist before rollout; otherwise the
        # migration job can look green while production returns HTTP 500.
        critical_schema_migrations = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(100)",
            "UPDATE users SET email = 'user-' || id || '@local.invalid' WHERE email IS NULL OR btrim(email) = ''",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS user_group VARCHAR(50) DEFAULT 'free'",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS session_nonce VARCHAR(36)",
            "UPDATE users SET session_nonce = md5(random()::text || clock_timestamp()::text) WHERE session_nonce IS NULL OR session_nonce = ''",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS distribution_role VARCHAR(40)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS example_prompt TEXT",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS example_assets JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_cap_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_cap_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_cap_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_starts_at TIMESTAMP",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_ends_at TIMESTAMP",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS markup_ratio DOUBLE PRECISION DEFAULT 1.3",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS pricing_mode VARCHAR(20) DEFAULT 'token'",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS pricing_rules JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_source_cost VARCHAR(20)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_source_cap VARCHAR(20)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_updated_at TIMESTAMP",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS distribution_commission_cap_rate DOUBLE PRECISION",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS context_length INTEGER DEFAULT 8000",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_profile VARCHAR(60)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_version VARCHAR(40) DEFAULT 'v1'",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_fixed_parameters JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_allowed_parameters JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS tags JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS is_hot BOOLEAN DEFAULT FALSE",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS group_ratios JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS test_status VARCHAR(20) DEFAULT 'untested'",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS test_error VARCHAR(500)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS test_latency_ms INTEGER",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS tested_at TIMESTAMP",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS channel_model_id VARCHAR(36)",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS priority INTEGER DEFAULT 0",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS weight INTEGER",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS endpoint_type VARCHAR(40)",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS protocol_profile VARCHAR(60)",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS test_payload JSON",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS created_at TIMESTAMP",
            "CREATE INDEX IF NOT EXISTS ix_model_providers_channel_model_id ON model_providers(channel_model_id)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS channel_group VARCHAR(50)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS tags JSON",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_account_type VARCHAR(20) DEFAULT 'third_party'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_monitoring_mode VARCHAR(20) DEFAULT 'disabled'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_unit VARCHAR(20) DEFAULT 'CNY'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_sync_interval_seconds INTEGER DEFAULT 1800",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_last_sync_attempt_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_sync_error VARCHAR(500)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_breakdown JSONB",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance DOUBLE PRECISION",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance_currency VARCHAR(20) DEFAULT 'CNY'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance_updated_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance_source VARCHAR(20)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS estimated_balance DOUBLE PRECISION",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS estimated_balance_updated_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_freshness_status VARCHAR(20)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_status VARCHAR(20)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS low_balance_threshold DOUBLE PRECISION DEFAULT 200.0",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS critical_balance_threshold DOUBLE PRECISION DEFAULT 50.0",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_check_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS auto_disable_on_exhausted BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS max_concurrency INTEGER DEFAULT 0",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER DEFAULT 30",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS error_rate_threshold DOUBLE PRECISION DEFAULT 0.5",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS cooldown_seconds INTEGER DEFAULT 300",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS auto_disabled_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS model_catalog_enabled BOOLEAN DEFAULT TRUE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS auto_sync_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS sync_interval_seconds INTEGER DEFAULT 3600",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS last_synced_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS sync_status VARCHAR(500)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS sync_remove_stale BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS pricing_sync_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS last_pricing_synced_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS pricing_sync_status VARCHAR(500)",
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_indexes
                    WHERE schemaname = current_schema()
                      AND indexname = 'uq_channels_identity_name_base_url'
                ) THEN
                    IF EXISTS (
                        SELECT 1
                        FROM (
                            SELECT lower(btrim(name)) AS name_key,
                                   lower(rtrim(btrim(base_url), '/')) AS base_url_key,
                                   count(*) AS duplicate_count
                            FROM channels
                            GROUP BY 1, 2
                            HAVING count(*) > 1
                        ) duplicates
                    ) THEN
                        RAISE NOTICE 'Skipping uq_channels_identity_name_base_url because duplicate channel identities exist';
                    ELSE
                        EXECUTE 'CREATE UNIQUE INDEX uq_channels_identity_name_base_url ON channels (lower(btrim(name)), lower(rtrim(btrim(base_url), ''/'')))';
                    END IF;
                END IF;
            END $$;
            """,
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS public_model_key VARCHAR(100)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS pricing_mode VARCHAR(20) DEFAULT 'token'",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS cache_creation_price DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS cache_read_price DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS price_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS price_source VARCHAR(20)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS endpoint_type VARCHAR(40)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS protocol_profile VARCHAR(60)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_payload JSON",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS fixed_parameters JSON",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS allowed_parameters JSON",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS fallback_priority INTEGER DEFAULT 0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS availability_tracking BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS availability_status VARCHAR(20) DEFAULT 'manual'",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS missing_since TIMESTAMP",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS missing_sync_count INTEGER DEFAULT 0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS availability_reason VARCHAR(500)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_status VARCHAR(20)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_latency_ms INTEGER",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_error VARCHAR(500)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS tested_at TIMESTAMP",
        ]
        if conn.dialect.name == "postgresql":
            for sql in critical_schema_migrations:
                if " ADD COLUMN IF NOT EXISTS " in sql:
                    table_name, column_def = sql[len("ALTER TABLE "):].split(" ADD COLUMN IF NOT EXISTS ", 1)
                    column_name = column_def.split()[0]
                    exists = await conn.execute(
                        sa_text(
                            """
                            SELECT 1
                            FROM information_schema.columns
                            WHERE table_schema = current_schema()
                              AND table_name = :table_name
                              AND column_name = :column_name
                            """
                        ),
                        {"table_name": table_name, "column_name": column_name},
                    )
                    if exists.scalar_one_or_none():
                        continue
                migration_log.info("Applying critical schema migration: %s", sql)
                async with conn.begin_nested():
                    await conn.execute(sa_text(sql))
        await conn.commit()
        # 追加列迁移：为已存在的表安全地添加新列 (PostgreSQL 语法)
        migrations = [
            "ALTER TABLE api_keys ADD COLUMN IF NOT EXISTS allowed_ips JSON",
            # Channel 增强字段
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS channel_group VARCHAR(50)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS tags JSON",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS max_concurrency INTEGER DEFAULT 0",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS timeout_seconds INTEGER DEFAULT 30",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS error_rate_threshold DOUBLE PRECISION DEFAULT 0.5",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS cooldown_seconds INTEGER DEFAULT 300",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS auto_disabled_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_account_type VARCHAR(20) DEFAULT 'third_party'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_monitoring_mode VARCHAR(20) DEFAULT 'disabled'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_unit VARCHAR(20) DEFAULT 'CNY'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_sync_interval_seconds INTEGER DEFAULT 1800",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_last_sync_attempt_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_sync_error VARCHAR(500)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_breakdown JSONB",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance DOUBLE PRECISION",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance_currency VARCHAR(20) DEFAULT 'CNY'",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance_updated_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS reported_balance_source VARCHAR(20)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS estimated_balance DOUBLE PRECISION",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS estimated_balance_updated_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_freshness_status VARCHAR(20)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_status VARCHAR(20)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS low_balance_threshold DOUBLE PRECISION DEFAULT 200.0",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS critical_balance_threshold DOUBLE PRECISION DEFAULT 50.0",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_check_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS auto_disable_on_exhausted BOOLEAN DEFAULT FALSE",
            # UsageLog 增强字段
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS request_body TEXT",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS response_body TEXT",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS ttft_ms INTEGER",
            # User 用户组字段
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS user_group VARCHAR(50) DEFAULT 'free'",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS session_nonce VARCHAR(36)",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS distribution_role VARCHAR(40)",
            "CREATE INDEX IF NOT EXISTS ix_users_distribution_role ON users(distribution_role)",
            # 组织模型可见性策略与成员附加白名单
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS model_allow_extra JSON",
            "ALTER TABLE organizations ADD COLUMN IF NOT EXISTS model_policy JSON",
            "UPDATE users SET session_nonce = md5(random()::text || clock_timestamp()::text) WHERE session_nonce IS NULL OR session_nonce = ''",
            "UPDATE users SET email = 'user-' || id || '@local.invalid' WHERE email IS NULL OR btrim(email) = ''",
            "ALTER TABLE users ALTER COLUMN email SET NOT NULL",
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON users(email)",
            # PublishedModel tags 字段
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS tags JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS is_hot BOOLEAN DEFAULT FALSE",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS example_prompt TEXT",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS example_assets JSON",
            # 对外模型契约：文档、请求校验与故障切换不再依赖当前首选渠道。
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_profile VARCHAR(60)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_version VARCHAR(40) DEFAULT 'v1'",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_fixed_parameters JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_allowed_parameters JSON",
            # AsyncTask 视频模型字段
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS request_id VARCHAR(36)",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(100)",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS model_name VARCHAR(100)",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS upstream_task_id VARCHAR(200)",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS input_tokens INTEGER DEFAULT 0",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS output_tokens INTEGER DEFAULT 0",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS channel_cost_log_id VARCHAR(36)",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS poll_failures INTEGER DEFAULT 0",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS last_polled_at TIMESTAMP",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS last_poll_error TEXT",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS refunded_at TIMESTAMP",
            "ALTER TABLE async_tasks ADD COLUMN IF NOT EXISTS refund_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_status VARCHAR(20) DEFAULT 'none'",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_reason TEXT",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_request_no VARCHAR(64)",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_operator VARCHAR(50)",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_response TEXT",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS refunded_at TIMESTAMP",
            "UPDATE payments SET refund_status = CASE WHEN status = 'refunded' THEN 'success' ELSE 'none' END WHERE refund_status IS NULL OR refund_status = ''",
            "UPDATE payments SET refund_amount = COALESCE(amount, 0.0) WHERE status = 'refunded' AND COALESCE(refund_amount, 0.0) = 0.0",
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_payments_refund_request_no ON payments(refund_request_no)",
            "CREATE INDEX IF NOT EXISTS ix_async_tasks_request_id ON async_tasks(request_id)",
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_async_tasks_idempotency_key_unique ON async_tasks(idempotency_key) WHERE idempotency_key IS NOT NULL",
            "CREATE TABLE IF NOT EXISTS channel_cost_logs (id VARCHAR(36) PRIMARY KEY, channel_id VARCHAR(36) NOT NULL, provider_id VARCHAR(36), published_model_id VARCHAR(36), request_id VARCHAR(36), task_id VARCHAR(36), api_key_id VARCHAR(36) NOT NULL, user_id VARCHAR(36) NOT NULL, org_id VARCHAR(36), upstream_model VARCHAR(100) NOT NULL, request_type VARCHAR(30) DEFAULT 'chat', billing_unit VARCHAR(20) DEFAULT 'token', cost_amount DOUBLE PRECISION DEFAULT 0.0, currency VARCHAR(20) DEFAULT 'CNY', prompt_tokens INTEGER DEFAULT 0, completion_tokens INTEGER DEFAULT 0, cache_creation_tokens INTEGER DEFAULT 0, cache_read_tokens INTEGER DEFAULT 0, billed_requests INTEGER DEFAULT 0, billed_seconds INTEGER DEFAULT 0, status VARCHAR(20) DEFAULT 'confirmed', source VARCHAR(30) DEFAULT 'runtime', error_message TEXT, created_at TIMESTAMP, confirmed_at TIMESTAMP)",
            "CREATE INDEX IF NOT EXISTS ix_channel_cost_logs_channel_id ON channel_cost_logs(channel_id)",
            "CREATE INDEX IF NOT EXISTS ix_channel_cost_logs_request_id ON channel_cost_logs(request_id)",
            "CREATE INDEX IF NOT EXISTS ix_channel_cost_logs_task_id ON channel_cost_logs(task_id)",
            "CREATE INDEX IF NOT EXISTS ix_channel_cost_logs_created_at ON channel_cost_logs(created_at)",
            "CREATE TABLE IF NOT EXISTS balance_adjustments (id VARCHAR(36) PRIMARY KEY, user_id VARCHAR(36), org_id VARCHAR(36), api_key_id VARCHAR(36), request_id VARCHAR(36), task_id VARCHAR(36), adjustment_type VARCHAR(30) NOT NULL, direction VARCHAR(10) NOT NULL, amount DOUBLE PRECISION NOT NULL, balance_before DOUBLE PRECISION, balance_after DOUBLE PRECISION, status VARCHAR(20) DEFAULT 'applied', reason TEXT, source VARCHAR(30), operator VARCHAR(50), created_at TIMESTAMP)",
            "CREATE INDEX IF NOT EXISTS ix_balance_adjustments_user_id ON balance_adjustments(user_id)",
            "CREATE INDEX IF NOT EXISTS ix_balance_adjustments_org_id ON balance_adjustments(org_id)",
            "CREATE INDEX IF NOT EXISTS ix_balance_adjustments_api_key_id ON balance_adjustments(api_key_id)",
            "CREATE INDEX IF NOT EXISTS ix_balance_adjustments_request_id ON balance_adjustments(request_id)",
            "CREATE INDEX IF NOT EXISTS ix_balance_adjustments_task_id ON balance_adjustments(task_id)",
            "CREATE INDEX IF NOT EXISTS ix_balance_adjustments_created_at ON balance_adjustments(created_at)",
            "CREATE TABLE IF NOT EXISTS user_invite_codes (id VARCHAR(36) PRIMARY KEY, user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE, invite_code VARCHAR(32) NOT NULL UNIQUE, status VARCHAR(20) DEFAULT 'active', created_at TIMESTAMP, updated_at TIMESTAMP, last_used_at TIMESTAMP)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_codes_user_id ON user_invite_codes(user_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_codes_invite_code ON user_invite_codes(invite_code)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_codes_status ON user_invite_codes(status)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_codes_created_at ON user_invite_codes(created_at)",
            "CREATE TABLE IF NOT EXISTS user_invite_relations (id VARCHAR(36) PRIMARY KEY, inviter_user_id VARCHAR(36) NOT NULL REFERENCES users(id), invitee_user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE, invite_code_id VARCHAR(36) NOT NULL REFERENCES user_invite_codes(id), invite_code_snapshot VARCHAR(32) NOT NULL, status VARCHAR(20) DEFAULT 'valid', registered_at TIMESTAMP, client_ip VARCHAR(64), user_agent VARCHAR(500), device_fingerprint_hash VARCHAR(128), email_domain VARCHAR(120), risk_score INTEGER DEFAULT 0, risk_level VARCHAR(20) DEFAULT 'normal', risk_reasons TEXT, created_at TIMESTAMP)",
            "ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS device_fingerprint_hash VARCHAR(128)",
            "ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS email_domain VARCHAR(120)",
            "ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS risk_score INTEGER DEFAULT 0",
            "ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS risk_level VARCHAR(20) DEFAULT 'normal'",
            "ALTER TABLE user_invite_relations ADD COLUMN IF NOT EXISTS risk_reasons TEXT",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_inviter_user_id ON user_invite_relations(inviter_user_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_invitee_user_id ON user_invite_relations(invitee_user_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_invite_code_id ON user_invite_relations(invite_code_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_status ON user_invite_relations(status)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_device_fingerprint_hash ON user_invite_relations(device_fingerprint_hash)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_email_domain ON user_invite_relations(email_domain)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_risk_score ON user_invite_relations(risk_score)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_risk_level ON user_invite_relations(risk_level)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_registered_at ON user_invite_relations(registered_at)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_relations_created_at ON user_invite_relations(created_at)",
            "CREATE TABLE IF NOT EXISTS user_invite_rewards (id VARCHAR(36) PRIMARY KEY, relation_id VARCHAR(36) NOT NULL UNIQUE REFERENCES user_invite_relations(id) ON DELETE CASCADE, inviter_user_id VARCHAR(36) NOT NULL REFERENCES users(id), invitee_user_id VARCHAR(36) NOT NULL REFERENCES users(id), trigger_type VARCHAR(40) DEFAULT 'register_success', amount_snapshot DOUBLE PRECISION DEFAULT 0.0, status VARCHAR(20) DEFAULT 'applied', balance_adjustment_id VARCHAR(36) REFERENCES balance_adjustments(id), revoke_adjustment_id VARCHAR(36) REFERENCES balance_adjustments(id), applied_at TIMESTAMP, available_at TIMESTAMP, release_condition VARCHAR(40), blocked_reason TEXT, revoked_at TIMESTAMP, revoke_reason TEXT, created_at TIMESTAMP)",
            "ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS available_at TIMESTAMP",
            "ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS release_condition VARCHAR(40)",
            "ALTER TABLE user_invite_rewards ADD COLUMN IF NOT EXISTS blocked_reason TEXT",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_relation_id ON user_invite_rewards(relation_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_inviter_user_id ON user_invite_rewards(inviter_user_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_invitee_user_id ON user_invite_rewards(invitee_user_id)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_trigger_type ON user_invite_rewards(trigger_type)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_status ON user_invite_rewards(status)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_applied_at ON user_invite_rewards(applied_at)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_available_at ON user_invite_rewards(available_at)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_release_condition ON user_invite_rewards(release_condition)",
            "CREATE INDEX IF NOT EXISTS ix_user_invite_rewards_created_at ON user_invite_rewards(created_at)",
            "CREATE TABLE IF NOT EXISTS reconciliation_issues (id VARCHAR(36) PRIMARY KEY, issue_type VARCHAR(50) NOT NULL, issue_key VARCHAR(200) NOT NULL UNIQUE, severity VARCHAR(20) DEFAULT 'warning', status VARCHAR(20) DEFAULT 'open', title VARCHAR(200) NOT NULL, detail TEXT, model_name VARCHAR(100), request_id VARCHAR(36), task_id VARCHAR(36), channel_name VARCHAR(100), actor_name VARCHAR(100), charge_amount DOUBLE PRECISION, cost_amount DOUBLE PRECISION, profit_amount DOUBLE PRECISION, payload_json TEXT, first_detected_at TIMESTAMP, last_detected_at TIMESTAMP, resolved_at TIMESTAMP, created_at TIMESTAMP, updated_at TIMESTAMP)",
            "ALTER TABLE reconciliation_issues ADD COLUMN IF NOT EXISTS handling_note TEXT",
            "ALTER TABLE reconciliation_issues ADD COLUMN IF NOT EXISTS handled_by VARCHAR(50)",
            "ALTER TABLE reconciliation_issues ADD COLUMN IF NOT EXISTS handled_at TIMESTAMP",
            "CREATE INDEX IF NOT EXISTS ix_reconciliation_issues_issue_type ON reconciliation_issues(issue_type)",
            "CREATE INDEX IF NOT EXISTS ix_reconciliation_issues_status ON reconciliation_issues(status)",
            "CREATE INDEX IF NOT EXISTS ix_reconciliation_issues_last_detected_at ON reconciliation_issues(last_detected_at)",
            "CREATE INDEX IF NOT EXISTS ix_reconciliation_issues_request_id ON reconciliation_issues(request_id)",
            "CREATE INDEX IF NOT EXISTS ix_reconciliation_issues_task_id ON reconciliation_issues(task_id)",
            "CREATE TABLE IF NOT EXISTS task_error_logs (id VARCHAR(36) PRIMARY KEY, task_id VARCHAR(36), request_id VARCHAR(36), user_id VARCHAR(36), org_id VARCHAR(36), api_key_id VARCHAR(36), channel_id VARCHAR(36), task_type VARCHAR(50) NOT NULL, model_name VARCHAR(100), stage VARCHAR(30) DEFAULT 'runtime', error_code VARCHAR(100), error_message TEXT NOT NULL, detail_json TEXT, created_at TIMESTAMP)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_task_id ON task_error_logs(task_id)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_request_id ON task_error_logs(request_id)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_user_id ON task_error_logs(user_id)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_org_id ON task_error_logs(org_id)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_channel_id ON task_error_logs(channel_id)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_task_type ON task_error_logs(task_type)",
            "CREATE INDEX IF NOT EXISTS ix_task_error_logs_created_at ON task_error_logs(created_at)",
            "ALTER TABLE feedback_items ADD COLUMN IF NOT EXISTS last_message_content TEXT",
            "ALTER TABLE feedback_items ADD COLUMN IF NOT EXISTS last_message_at TIMESTAMP",
            "ALTER TABLE feedback_items ADD COLUMN IF NOT EXISTS last_sender_user_id VARCHAR(36)",
            "ALTER TABLE feedback_items ADD COLUMN IF NOT EXISTS message_count INTEGER DEFAULT 0",
            "ALTER TABLE feedback_items ADD COLUMN IF NOT EXISTS sender_last_read_at TIMESTAMP",
            "ALTER TABLE feedback_items ADD COLUMN IF NOT EXISTS recipient_last_read_at TIMESTAMP",
            "CREATE TABLE IF NOT EXISTS feedback_messages (id VARCHAR(36) PRIMARY KEY, feedback_id VARCHAR(36) NOT NULL REFERENCES feedback_items(id) ON DELETE CASCADE, sender_user_id VARCHAR(36) NOT NULL, sender_username VARCHAR(50) NOT NULL, sender_role VARCHAR(20) NOT NULL, content TEXT NOT NULL, created_at TIMESTAMP)",
            "CREATE INDEX IF NOT EXISTS ix_feedback_messages_feedback_id ON feedback_messages(feedback_id)",
            "CREATE INDEX IF NOT EXISTS ix_feedback_messages_sender_user_id ON feedback_messages(sender_user_id)",
            "CREATE INDEX IF NOT EXISTS ix_feedback_messages_created_at ON feedback_messages(created_at)",
            # PublishedModel 原厂公开参考价字段
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_cap_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_cap_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_cap_request DOUBLE PRECISION DEFAULT 0.0",
            # PublishedModel 三层价格结构
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cost_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS cap_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS sale_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_starts_at TIMESTAMP",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_ends_at TIMESTAMP",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_input DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_output DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_cache_creation DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_cache_read DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_per_request DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS limited_sale_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS markup_ratio DOUBLE PRECISION DEFAULT 1.3",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS pricing_mode VARCHAR(20) DEFAULT 'token'",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS pricing_rules JSON",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_source_cost VARCHAR(20)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_source_cap VARCHAR(20)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS price_updated_at TIMESTAMP",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS distribution_commission_cap_rate DOUBLE PRECISION",
            "ALTER TABLE published_models ALTER COLUMN distribution_commission_cap_rate DROP DEFAULT",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS context_length INTEGER DEFAULT 8000",
            # PublishedModel 检测状态字段
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS test_status VARCHAR(20) DEFAULT 'untested'",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS test_error VARCHAR(500)",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS test_latency_ms INTEGER",
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS tested_at TIMESTAMP",
            # Channel 模型自动同步字段
            # 模型目录能力与账户余额类型独立：自建 vLLM 可能提供 /v1/models，
            # 也可能完全没有；只有管理员明确确认后才展示目录相关操作。
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS model_catalog_enabled BOOLEAN",
            """UPDATE channels
               SET model_catalog_enabled = CASE
                   WHEN LOWER(COALESCE(provider, '')) IN ('vidu', 'kling', 'anthropic', 'gemini', 'azure') THEN FALSE
                   WHEN COALESCE(balance_account_type, 'third_party') = 'self_hosted' THEN FALSE
                   ELSE TRUE
               END
               WHERE model_catalog_enabled IS NULL""",
            "ALTER TABLE channels ALTER COLUMN model_catalog_enabled SET DEFAULT TRUE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS auto_sync_enabled BOOLEAN DEFAULT FALSE",
            # 目录能力关闭的渠道绝不参与后台目录校验。余额是否适用与此无关。
            "UPDATE channels SET auto_sync_enabled = FALSE WHERE COALESCE(model_catalog_enabled, FALSE) = FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS sync_interval_seconds INTEGER DEFAULT 3600",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS last_synced_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS sync_status VARCHAR(500)",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS sync_remove_stale BOOLEAN DEFAULT FALSE",
            # ChannelModel 检测状态字段（持久化检测结果）
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_status VARCHAR(20)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_latency_ms INTEGER",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_error VARCHAR(500)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS tested_at TIMESTAMP",
            # UsageLog 缓存 Token 字段
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cache_creation_tokens INTEGER DEFAULT 0",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cache_read_tokens INTEGER DEFAULT 0",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS billed_requests INTEGER DEFAULT 0",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS billed_seconds INTEGER DEFAULT 0",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS billing_unit VARCHAR(20) DEFAULT 'token'",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS pricing_mode_snapshot VARCHAR(20)",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS markup_ratio_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cost_input_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cost_output_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cost_cache_creation_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cost_cache_read_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cost_per_request_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cost_per_second_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cap_input_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cap_output_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cap_cache_creation_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cap_cache_read_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cap_per_request_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS cap_per_second_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS sale_input_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS sale_output_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS sale_cache_creation_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS sale_cache_read_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS sale_per_request_snapshot DOUBLE PRECISION",
            "ALTER TABLE usage_logs ADD COLUMN IF NOT EXISTS sale_per_second_snapshot DOUBLE PRECISION",
            # PublishedModel 用户组倍率
            "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS group_ratios JSON",
            # ChannelModel 渠道成本字段
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS pricing_mode VARCHAR(20) DEFAULT 'token'",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS price_per_second DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS cache_creation_price DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS cache_read_price DOUBLE PRECISION DEFAULT 0.0",
            # 可选的智能发现聚合提示。它不参与运行时模型路由。
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS public_model_key VARCHAR(100)",
            # ChannelModel 价格来源标识
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS price_source VARCHAR(20)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS endpoint_type VARCHAR(40)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS protocol_profile VARCHAR(60)",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS test_payload JSON",
            # 渠道 SKU：保存固定上游参数和用户可调参数约束。费率仍沿用既有 CNY
            # 成本字段，避免积分展示单位进入结算主链路。
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS fixed_parameters JSON",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS allowed_parameters JSON",
            # ChannelModel 上游目录轻量可用性状态。目录缺失只会隔离当前渠道映射，绝不删除模型。
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS availability_tracking BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS availability_status VARCHAR(20) DEFAULT 'manual'",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMP",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS missing_since TIMESTAMP",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS missing_sync_count INTEGER DEFAULT 0",
            "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS availability_reason VARCHAR(500)",
            # 已开启通用目录同步的历史渠道模型纳入安全跟踪；首次缺失仅提示，连续三次成功同步
            # 未发现才会隔离，因此不会因一次上游抖动停止路由。
            """UPDATE channel_models cm
               SET availability_tracking = TRUE,
                   availability_status = CASE
                     WHEN cm.is_active THEN 'active'
                     ELSE 'isolated'
                   END
               FROM channels c
               WHERE cm.channel_id = c.id
                 AND c.auto_sync_enabled = TRUE
                 AND c.model_catalog_enabled = TRUE
                 -- 只初始化旧数据。管理员已选择“手工维护/手工隔离”的模型
                 -- 会写入原因说明，后续启动绝不能再次被迁移逻辑接管。
                 AND COALESCE(cm.availability_tracking, FALSE) = FALSE
                 AND COALESCE(cm.availability_status, 'manual') = 'manual'
                 AND cm.availability_reason IS NULL
                 AND cm.last_seen_at IS NULL
                 AND cm.missing_since IS NULL
                 AND COALESCE(cm.missing_sync_count, 0) = 0""",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS endpoint_type VARCHAR(40)",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS protocol_profile VARCHAR(60)",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS test_payload JSON",
            "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS channel_model_id VARCHAR(36)",
            "CREATE INDEX IF NOT EXISTS ix_model_providers_channel_model_id ON model_providers(channel_model_id)",
            # Kling 原厂适配器当前承接图片生成。历史上新增 SKU 时如果没显式选择
            # protocol_profile，可能被保存成通用 responses_media；这里修正路由档案，
            # 不修改任何成本价、参考价或用户售价。
            """UPDATE channel_models cm
               SET endpoint_type = 'responses',
                   protocol_profile = 'kling_text2image'
               FROM channels c
               WHERE cm.channel_id = c.id
                 AND LOWER(COALESCE(c.provider, '')) = 'kling'
                 AND COALESCE(NULLIF(cm.endpoint_type, ''), 'responses') IN ('responses', 'images_generations')
                 AND COALESCE(NULLIF(cm.protocol_profile, ''), '') IN ('', 'responses_media', 'responses_default', 'openai_image')""",
            # 精确绑定到渠道 SKU 后，发布绑定应继承 SKU 的真实协议档案。
            # 旧数据曾把 Vidu/Kling 这类原厂媒体 SKU 保存成通用 responses，
            # 会导致发布页检测误走错误端点并把模型标成不可用。
            """UPDATE published_models pm
               SET test_status = 'untested',
                   test_error = NULL,
                   test_latency_ms = NULL
               WHERE pm.test_status = 'failed'
                 AND EXISTS (
                   SELECT 1
                   FROM model_providers mp
                   JOIN channel_models cm ON cm.id = mp.channel_model_id
                   WHERE mp.published_model_id = pm.id
                     AND (
                       (cm.protocol_profile IS NOT NULL AND mp.protocol_profile IS DISTINCT FROM cm.protocol_profile)
                       OR (cm.endpoint_type IS NOT NULL AND mp.endpoint_type IS DISTINCT FROM cm.endpoint_type)
                     )
                 )""",
            """UPDATE model_providers mp
               SET endpoint_type = COALESCE(cm.endpoint_type, mp.endpoint_type),
                   protocol_profile = COALESCE(cm.protocol_profile, mp.protocol_profile),
                   test_payload = COALESCE(mp.test_payload, cm.test_payload)
               FROM channel_models cm
               WHERE cm.id = mp.channel_model_id
                 AND (
                   (cm.protocol_profile IS NOT NULL AND mp.protocol_profile IS DISTINCT FROM cm.protocol_profile)
                   OR (cm.endpoint_type IS NOT NULL AND mp.endpoint_type IS DISTINCT FROM cm.endpoint_type)
                   OR (mp.test_payload IS NULL AND cm.test_payload IS NOT NULL)
                 )""",
            """UPDATE channel_models
               SET endpoint_type = 'images_generations',
                   protocol_profile = 'openai_image'
               WHERE LOWER(COALESCE(upstream_model, model_name, '')) LIKE 'gpt-image%'
                 AND COALESCE(endpoint_type, 'chat_completions') = 'chat_completions'
                 AND COALESCE(protocol_profile, 'openai_chat') = 'openai_chat'""",
            """UPDATE model_providers mp
               SET endpoint_type = 'images_generations',
                   protocol_profile = 'openai_image'
               FROM published_models pm
               WHERE pm.id = mp.published_model_id
                 AND (
                   LOWER(COALESCE(pm.model_id, '')) LIKE 'gpt-image%'
                   OR LOWER(COALESCE(mp.upstream_model, '')) LIKE 'gpt-image%'
                   OR pm.contract_profile = 'openai_image'
                 )
                 AND COALESCE(mp.endpoint_type, 'chat_completions') = 'chat_completions'
                 AND COALESCE(mp.protocol_profile, 'openai_chat') = 'openai_chat'""",
            """UPDATE published_models pm
               SET test_status = 'untested',
                   test_error = NULL,
                   test_latency_ms = NULL
               WHERE pm.test_status = 'failed'
                 AND EXISTS (
                   SELECT 1
                   FROM model_providers mp
                   WHERE mp.published_model_id = pm.id
                     AND (
                       (mp.protocol_profile IN ('vidu_text2video', 'vidu_img2video', 'vidu_text2image')
                        AND pm.test_error ILIKE 'HTTP 404%')
                       OR (mp.protocol_profile = 'dmx_vidu_text2video'
                           AND pm.test_error ILIKE '%cannot unmarshal array%')
                     )
                 )""",
            # Channel 价格自动同步字段
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS pricing_sync_enabled BOOLEAN DEFAULT FALSE",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS last_pricing_synced_at TIMESTAMP",
            "ALTER TABLE channels ADD COLUMN IF NOT EXISTS pricing_sync_status VARCHAR(500)",
            # 渠道成本由管理员确认维护，不再后台自动覆盖。
            "UPDATE channels SET pricing_sync_enabled = FALSE WHERE pricing_sync_enabled = TRUE",
            # 原生适配器没有通用 /v1/models，关闭遗留模型同步开关并清理原始 HTTP 错误。
            """UPDATE channels
               SET auto_sync_enabled = FALSE,
                   sync_status = '该原生适配器不支持通用 /v1/models 自动同步，请手动维护渠道模型'
               WHERE LOWER(COALESCE(provider, '')) IN ('vidu', 'kling', 'anthropic', 'gemini', 'azure')""",
            """UPDATE channel_models
               SET endpoint_type = 'responses'
               WHERE protocol_profile = 'kling_text2image'
                 AND COALESCE(endpoint_type, '') <> 'responses'""",
            """UPDATE model_providers
               SET endpoint_type = 'responses'
               WHERE protocol_profile = 'kling_text2image'
                 AND COALESCE(endpoint_type, '') <> 'responses'""",
            """UPDATE published_models
               SET contract_profile = 'dmx_responses_image'
               WHERE category = 'image'
                 AND COALESCE(contract_profile, '') = ''
                 AND LOWER(model_id) LIKE '%wan%'
                 AND (
                   LOWER(model_id) LIKE '%t2i%'
                   OR LOWER(model_id) LIKE '%i2i%'
                   OR LOWER(model_id) LIKE '%image%'
                 )""",
            """UPDATE channel_models
               SET pricing_mode = CASE
                   WHEN COALESCE(price_per_second, 0) > 0 THEN 'second'
                   WHEN COALESCE(price_per_request, 0) > 0 THEN 'request'
                   ELSE 'token'
               END
               WHERE pricing_mode IS NULL OR pricing_mode = 'token'""",
            # 历史原生媒体模型尚未录入成本时，按已保存调用档案补全正确计费单位；
            # 若已有任何成本，绝不猜测或覆盖管理员原有的 Token 计费配置。
            """UPDATE channel_models
               SET pricing_mode = 'second'
               WHERE pricing_mode = 'token'
                 AND protocol_profile IN ('vidu_text2video', 'vidu_img2video')
                 AND COALESCE(input_price, 0) = 0
                 AND COALESCE(output_price, 0) = 0
                 AND COALESCE(price_per_request, 0) = 0
                 AND COALESCE(price_per_second, 0) = 0""",
            """UPDATE channel_models
               SET pricing_mode = 'request'
               WHERE pricing_mode = 'token'
                 AND protocol_profile IN ('vidu_text2image', 'kling_text2image')
                 AND COALESCE(input_price, 0) = 0
                 AND COALESCE(output_price, 0) = 0
                 AND COALESCE(price_per_request, 0) = 0
                 AND COALESCE(price_per_second, 0) = 0""",
            # usage_logs.channel_id 改为可空，支持删除渠道后保留日志
            "ALTER TABLE usage_logs ALTER COLUMN channel_id DROP NOT NULL",
            "ALTER TABLE distribution_revenue_events ADD COLUMN IF NOT EXISTS source_commission_rate_snapshot DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_revenue_events ADD COLUMN IF NOT EXISTS model_commission_cap_rate_snapshot DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_revenue_events ADD COLUMN IF NOT EXISTS runtime_margin_rate_snapshot DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS owner_user_id VARCHAR(36)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_recipient_type VARCHAR(20)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_recipient_name VARCHAR(120)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_account_type VARCHAR(20)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_bank_name VARCHAR(120)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_account_no VARCHAR(120)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_tax_id VARCHAR(100)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_identity_type VARCHAR(30)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_identity_no VARCHAR(120)",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_identity_verified BOOLEAN DEFAULT FALSE",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS invoice_required BOOLEAN DEFAULT FALSE",
            "ALTER TABLE distribution_sources ADD COLUMN IF NOT EXISTS payout_note TEXT",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS carry_in_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS carry_out_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS payable_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS minimum_payout_amount DOUBLE PRECISION DEFAULT 100.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS carried_from_settlement_id VARCHAR(36)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS carried_to_settlement_id VARCHAR(36)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS tax_withholding_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS suggested_tax_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS tax_policy VARCHAR(30)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS tax_status VARCHAR(20) DEFAULT 'pending'",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS tax_confirmed_by VARCHAR(50)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS tax_confirmed_at TIMESTAMP",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS actual_paid_amount DOUBLE PRECISION DEFAULT 0.0",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS payment_method VARCHAR(30)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS payment_reference_no VARCHAR(120)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS payment_remark TEXT",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS invoice_status VARCHAR(20) DEFAULT 'pending'",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS invoice_no VARCHAR(120)",
            "ALTER TABLE distribution_settlements ADD COLUMN IF NOT EXISTS invoice_remark TEXT",
            "UPDATE distribution_settlements SET payable_amount = COALESCE(final_amount, 0.0) WHERE COALESCE(payable_amount, 0.0) = 0.0",
            "CREATE INDEX IF NOT EXISTS ix_distribution_settlements_carried_from_settlement_id ON distribution_settlements(carried_from_settlement_id)",
            "CREATE INDEX IF NOT EXISTS ix_distribution_settlements_carried_to_settlement_id ON distribution_settlements(carried_to_settlement_id)",
            "CREATE TABLE IF NOT EXISTS distribution_settlement_attachments (id VARCHAR(36) PRIMARY KEY, settlement_id VARCHAR(36) NOT NULL REFERENCES distribution_settlements(id) ON DELETE CASCADE, attachment_type VARCHAR(30) NOT NULL, file_name VARCHAR(255) NOT NULL, storage_path VARCHAR(500) NOT NULL, content_type VARCHAR(100), file_size INTEGER DEFAULT 0, uploaded_by VARCHAR(50), uploaded_at TIMESTAMP, remark TEXT)",
            "CREATE INDEX IF NOT EXISTS ix_distribution_settlement_attachments_settlement_id ON distribution_settlement_attachments(settlement_id)",
            "CREATE INDEX IF NOT EXISTS ix_distribution_settlement_attachments_attachment_type ON distribution_settlement_attachments(attachment_type)",
            "CREATE INDEX IF NOT EXISTS ix_distribution_settlement_attachments_uploaded_at ON distribution_settlement_attachments(uploaded_at)",
            "CREATE INDEX IF NOT EXISTS ix_distribution_sources_owner_user_id ON distribution_sources(owner_user_id)",
            # 删除旧外键约束并重建为 ON DELETE SET NULL
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.table_constraints
                           WHERE constraint_name = 'usage_logs_channel_id_fkey'
                           AND table_name = 'usage_logs') THEN
                    ALTER TABLE usage_logs DROP CONSTRAINT usage_logs_channel_id_fkey;
                    ALTER TABLE usage_logs ADD CONSTRAINT usage_logs_channel_id_fkey
                        FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE SET NULL;
                END IF;
            END $$""",
            # 渠道删除时保留历史任务/成本审计记录，仅断开渠道引用
            """DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.table_constraints
                           WHERE constraint_name = 'async_tasks_channel_id_fkey'
                           AND table_name = 'async_tasks') THEN
                    ALTER TABLE async_tasks DROP CONSTRAINT async_tasks_channel_id_fkey;
                    ALTER TABLE async_tasks ADD CONSTRAINT async_tasks_channel_id_fkey
                        FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE SET NULL;
                END IF;
                IF EXISTS (SELECT 1 FROM information_schema.table_constraints
                           WHERE constraint_name = 'task_error_logs_channel_id_fkey'
                           AND table_name = 'task_error_logs') THEN
                    ALTER TABLE task_error_logs DROP CONSTRAINT task_error_logs_channel_id_fkey;
                    ALTER TABLE task_error_logs ADD CONSTRAINT task_error_logs_channel_id_fkey
                        FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE SET NULL;
                END IF;
                IF EXISTS (SELECT 1 FROM information_schema.table_constraints
                           WHERE constraint_name = 'channel_cost_logs_channel_id_fkey'
                           AND table_name = 'channel_cost_logs') THEN
                    ALTER TABLE channel_cost_logs ALTER COLUMN channel_id DROP NOT NULL;
                    ALTER TABLE channel_cost_logs DROP CONSTRAINT channel_cost_logs_channel_id_fkey;
                    ALTER TABLE channel_cost_logs ADD CONSTRAINT channel_cost_logs_channel_id_fkey
                        FOREIGN KEY (channel_id) REFERENCES channels(id) ON DELETE SET NULL;
                END IF;
            END $$""",
        ]
        for sql in migrations:
            try:
                async with conn.begin():
                    await conn.execute(sa_text(sql))
            except Exception:
                pass

        # 旧价格结构回填:
        # 历史模型只有 legacy input/output/price_per_request，新的 cost_* / sale_* 为空。
        # 回填规则尽量保守：
        # 1. cost_* 先继承 legacy 字段
        # 2. cap_* 继承旧的 price_cap_*
        # 3. 仅当 cap 明显高于 legacy 价格时，按倍率推导 sale_*；否则保持与 legacy 一致
        # 4. legacy 字段同步更新为 sale_*，避免仍有旧代码路径读到渠道成本价
        backfill_sql = [
            """
            UPDATE published_models
            SET
              cost_input = CASE
                WHEN cost_input = 0 AND input_price > 0 THEN input_price ELSE cost_input
              END,
              cost_output = CASE
                WHEN cost_output = 0 AND output_price > 0 THEN output_price ELSE cost_output
              END,
              cost_per_request = CASE
                WHEN cost_per_request = 0 AND price_per_request > 0 THEN price_per_request ELSE cost_per_request
              END,
              cap_input = CASE
                WHEN cap_input = 0 AND price_cap_input > 0 THEN price_cap_input ELSE cap_input
              END,
              cap_output = CASE
                WHEN cap_output = 0 AND price_cap_output > 0 THEN price_cap_output ELSE cap_output
              END,
              cap_per_request = CASE
                WHEN cap_per_request = 0 AND price_cap_request > 0 THEN price_cap_request ELSE cap_per_request
              END,
              price_source_cost = COALESCE(price_source_cost, 'manual'),
              price_source_cap = CASE
                WHEN (price_cap_input > 0 OR price_cap_output > 0 OR price_cap_request > 0)
                THEN COALESCE(price_source_cap, 'manual')
                ELSE price_source_cap
              END,
              price_updated_at = COALESCE(price_updated_at, NOW())
            WHERE
              (cost_input = 0 AND cost_output = 0 AND cost_per_request = 0)
              AND (input_price > 0 OR output_price > 0 OR price_per_request > 0)
            """,
            """
            UPDATE published_models
            SET
              sale_input = CASE
                WHEN sale_input > 0 THEN sale_input
                WHEN cost_input <= 0 THEN 0
                WHEN cap_input > cost_input
                  THEN LEAST(GREATEST(cost_input, cost_input * COALESCE(NULLIF(markup_ratio, 0), 1.3)), cap_input)
                ELSE cost_input
              END,
              sale_output = CASE
                WHEN sale_output > 0 THEN sale_output
                WHEN cost_output <= 0 THEN 0
                WHEN cap_output > cost_output
                  THEN LEAST(GREATEST(cost_output, cost_output * COALESCE(NULLIF(markup_ratio, 0), 1.3)), cap_output)
                ELSE cost_output
              END,
              sale_per_request = CASE
                WHEN sale_per_request > 0 THEN sale_per_request
                WHEN cost_per_request <= 0 THEN 0
                WHEN cap_per_request > cost_per_request
                  THEN LEAST(GREATEST(cost_per_request, cost_per_request * COALESCE(NULLIF(markup_ratio, 0), 1.3)), cap_per_request)
                ELSE cost_per_request
              END
            WHERE
              (sale_input = 0 AND sale_output = 0 AND sale_per_request = 0)
              AND (cost_input > 0 OR cost_output > 0 OR cost_per_request > 0)
            """,
            """
            UPDATE published_models
            SET
              input_price = CASE WHEN sale_input > 0 THEN sale_input ELSE input_price END,
              output_price = CASE WHEN sale_output > 0 THEN sale_output ELSE output_price END,
              price_per_request = CASE WHEN sale_per_request > 0 THEN sale_per_request ELSE price_per_request END
            WHERE
              (sale_input > 0 OR sale_output > 0 OR sale_per_request > 0)
              AND (
                input_price <> CASE WHEN sale_input > 0 THEN sale_input ELSE input_price END
                OR output_price <> CASE WHEN sale_output > 0 THEN sale_output ELSE output_price END
                OR price_per_request <> CASE WHEN sale_per_request > 0 THEN sale_per_request ELSE price_per_request END
              )
            """,
            """
            SELECT 1
            """,
            """
            UPDATE distribution_revenue_events
            SET
              source_commission_rate_snapshot = COALESCE(source_commission_rate_snapshot, commission_rate_snapshot, 0.0)
            WHERE source_commission_rate_snapshot IS NULL
              AND commission_rate_snapshot IS NOT NULL
            """,
            """
            UPDATE system_configs
            SET value = '5'
            WHERE key = 'user_invite_daily_reward_limit'
              AND (value IS NULL OR btrim(value) = '' OR value = '0')
            """,
        ]
        for sql in backfill_sql:
            try:
                async with conn.begin():
                    await conn.execute(sa_text(sql))
            except Exception:
                pass

        channel_balance_backfill_sql = [
            """
            UPDATE channels
            SET
              balance_account_type = CASE
                WHEN name ILIKE 'DGX Spark%' THEN 'self_hosted'
                ELSE COALESCE(NULLIF(balance_account_type, ''), 'third_party')
              END,
              balance_monitoring_mode = CASE
                WHEN name ILIKE 'DGX Spark%' THEN 'disabled'
                WHEN balance_monitoring_mode IN ('disabled', 'manual', 'api_sync')
                  AND balance_monitoring_mode <> 'disabled' THEN balance_monitoring_mode
                WHEN COALESCE(balance_check_enabled, FALSE) = TRUE
                  OR reported_balance IS NOT NULL OR balance IS NOT NULL THEN 'manual'
                ELSE COALESCE(NULLIF(balance_monitoring_mode, ''), 'disabled')
              END,
              balance_unit = COALESCE(NULLIF(balance_unit, ''), NULLIF(reported_balance_currency, ''), 'CNY')
            """,
            """
            UPDATE channels
            SET
              reported_balance = CASE
                WHEN reported_balance IS NULL AND balance IS NOT NULL THEN balance
                ELSE reported_balance
              END,
              reported_balance_currency = COALESCE(reported_balance_currency, 'CNY'),
              reported_balance_source = CASE
                WHEN reported_balance_source IS NULL AND balance IS NOT NULL THEN 'manual'
                ELSE reported_balance_source
              END,
              reported_balance_updated_at = CASE
                WHEN reported_balance_updated_at IS NULL AND balance IS NOT NULL THEN NOW()
                ELSE reported_balance_updated_at
              END,
              estimated_balance = CASE
                WHEN estimated_balance IS NULL AND balance IS NOT NULL THEN balance
                ELSE estimated_balance
              END,
              estimated_balance_updated_at = CASE
                WHEN estimated_balance_updated_at IS NULL AND balance IS NOT NULL THEN NOW()
                ELSE estimated_balance_updated_at
              END,
              balance_freshness_status = CASE
                WHEN balance_freshness_status IS NULL AND balance IS NOT NULL THEN 'fresh'
                WHEN balance_freshness_status IS NULL THEN 'unknown'
                ELSE balance_freshness_status
              END,
              balance_status = CASE
                WHEN balance_status IS NULL AND balance IS NULL THEN 'unknown'
                WHEN balance_status IS NULL AND balance <= 0 THEN 'exhausted'
                WHEN balance_status IS NULL AND balance <= COALESCE(low_balance_threshold, 200) THEN 'low'
                WHEN balance_status IS NULL THEN 'normal'
                ELSE balance_status
              END
            """
        ]
        for sql in channel_balance_backfill_sql:
            try:
                async with conn.begin():
                    await conn.execute(sa_text(sql))
            except Exception:
                pass
