from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.mark.asyncio
async def test_startup_migrations_disabled_skips_init_db(monkeypatch):
    from app import main

    init_db = AsyncMock()
    monkeypatch.setattr(main, "init_db", init_db)
    monkeypatch.setattr(
        main,
        "settings",
        SimpleNamespace(RUN_STARTUP_MIGRATIONS=False),
    )

    await main._run_startup_migrations_if_enabled()

    init_db.assert_not_awaited()


@pytest.mark.asyncio
async def test_startup_migrations_enabled_runs_init_db(monkeypatch):
    from app import main

    init_db = AsyncMock()
    monkeypatch.setattr(main, "init_db", init_db)
    monkeypatch.setattr(
        main,
        "settings",
        SimpleNamespace(RUN_STARTUP_MIGRATIONS=True),
    )

    await main._run_startup_migrations_if_enabled()

    init_db.assert_awaited_once()


@pytest.mark.asyncio
async def test_migration_entrypoint_runs_init_db(monkeypatch):
    from app import migrate

    init_db = AsyncMock()
    monkeypatch.setattr(migrate, "init_db", init_db)
    monkeypatch.setattr(
        migrate,
        "get_settings",
        lambda: SimpleNamespace(ENVIRONMENT="test"),
    )

    await migrate.run_migrations()

    init_db.assert_awaited_once()


def test_startup_migrations_include_published_model_context_length():
    source = Path("app/database.py").read_text()

    assert "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS context_length INTEGER DEFAULT 8000" in source


def test_core_catalog_migrations_run_before_best_effort_block():
    source = Path("app/database.py").read_text()
    critical_start = source.index("critical_schema_migrations = [")
    best_effort_start = source.index("# 追加列迁移")
    critical_block = source[critical_start:best_effort_start]

    required_sql = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(100)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS user_group VARCHAR(50) DEFAULT 'free'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS session_nonce VARCHAR(36)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS distribution_role VARCHAR(40)",
        "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS context_length INTEGER DEFAULT 8000",
        "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_profile VARCHAR(60)",
        "ALTER TABLE published_models ADD COLUMN IF NOT EXISTS contract_allowed_parameters JSON",
        "ALTER TABLE model_providers ADD COLUMN IF NOT EXISTS channel_model_id VARCHAR(36)",
        "ALTER TABLE channels ADD COLUMN IF NOT EXISTS balance_account_type VARCHAR(20) DEFAULT 'third_party'",
        "ALTER TABLE channels ADD COLUMN IF NOT EXISTS model_catalog_enabled BOOLEAN DEFAULT TRUE",
        "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS fixed_parameters JSON",
        "ALTER TABLE channel_models ADD COLUMN IF NOT EXISTS allowed_parameters JSON",
    ]

    for sql in required_sql:
        assert sql in critical_block
    assert "except Exception" not in critical_block


def test_core_catalog_migrations_guard_duplicate_channel_identities():
    source = Path("app/database.py").read_text()
    critical_start = source.index("critical_schema_migrations = [")
    best_effort_start = source.index("# 追加列迁移")
    critical_block = source[critical_start:best_effort_start]

    assert "uq_channels_identity_name_base_url" in critical_block
    assert "lower(btrim(name))" in critical_block
    assert "lower(rtrim(btrim(base_url), '/'))" in critical_block


def test_postgresql_migrations_configure_timeouts_before_schema_changes():
    source = Path("app/database.py").read_text()
    timeout_start = source.index("SET lock_timeout")
    critical_start = source.index("critical_schema_migrations = [")

    assert "DB_CONNECT_TIMEOUT_SECONDS" in source
    assert "SET application_name = 'ogllmapi-migration'" in source
    assert "SET statement_timeout" in source
    assert "SET idle_in_transaction_session_timeout" in source
    assert timeout_start < critical_start


def test_db_diagnostics_can_target_stale_autovacuum_lock_holders():
    source = Path("app/db_diagnostics.py").read_text()

    assert "activity.query ILIKE 'autovacuum:%'" in source
    assert "pg_terminate_backend(pid)" in source


def test_db_diagnostics_can_target_stale_migration_advisory_lock_holders():
    source = Path("app/db_diagnostics.py").read_text()

    assert "MIGRATION_ADVISORY_LOCK_HOLDERS_SQL" in source
    assert "held_lock.locktype = 'advisory'" in source
    assert "db_terminated_migration_advisory_lock_holders" in source


@pytest.mark.asyncio
async def test_postgresql_migration_lock_waits_until_available(monkeypatch):
    from app import database

    class FakeResult:
        def __init__(self, value):
            self.value = value

        def scalar(self):
            return self.value

    class FakeConn:
        def __init__(self):
            self.values = iter([False, True])
            self.calls = 0

        async def execute(self, _stmt, _params=None):
            self.calls += 1
            return FakeResult(next(self.values))

    sleep = AsyncMock()
    monkeypatch.setattr(database.asyncio, "sleep", sleep)
    monkeypatch.setattr(
        database,
        "time",
        SimpleNamespace(monotonic=Mock(side_effect=[0.0, 0.5])),
    )

    conn = FakeConn()
    await database._acquire_postgresql_migration_lock(
        conn,
        timeout_seconds=5.0,
        retry_seconds=0.25,
    )

    assert conn.calls == 2
    sleep.assert_awaited_once_with(0.25)


@pytest.mark.asyncio
async def test_postgresql_migration_lock_times_out(monkeypatch):
    from app import database

    class FakeResult:
        def scalar(self):
            return False

    class FakeConn:
        async def execute(self, _stmt, _params=None):
            return FakeResult()

    monkeypatch.setattr(database.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(
        database,
        "time",
        SimpleNamespace(monotonic=Mock(side_effect=[0.0, 2.0])),
    )

    with pytest.raises(RuntimeError, match="Another database migration is already running"):
        await database._acquire_postgresql_migration_lock(
            FakeConn(),
            timeout_seconds=1.0,
            retry_seconds=0.25,
        )
