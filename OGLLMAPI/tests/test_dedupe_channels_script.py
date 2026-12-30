import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from scripts.dedupe_channels import ChannelRow, _merge_channel


@pytest.mark.asyncio
async def test_merge_channel_moves_references_and_dedupes_models():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE channels (id TEXT PRIMARY KEY, name TEXT, provider TEXT, base_url TEXT)"))
        await conn.execute(text("CREATE TABLE channel_models (id TEXT PRIMARY KEY, channel_id TEXT, model_name TEXT, upstream_model TEXT)"))
        await conn.execute(text("CREATE TABLE model_providers (id TEXT PRIMARY KEY, channel_id TEXT, channel_model_id TEXT, upstream_model TEXT)"))
        await conn.execute(text("CREATE TABLE usage_logs (id TEXT PRIMARY KEY, channel_id TEXT)"))
        await conn.execute(text("CREATE TABLE channel_cost_logs (id TEXT PRIMARY KEY, channel_id TEXT)"))
        await conn.execute(text("CREATE TABLE async_tasks (id TEXT PRIMARY KEY, channel_id TEXT)"))
        await conn.execute(text("CREATE TABLE task_error_logs (id TEXT PRIMARY KEY, channel_id TEXT)"))

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        await session.execute(text("INSERT INTO channels VALUES ('keep', 'DMXAPI', 'openai', 'https://www.dmxapi.cn/v1')"))
        await session.execute(text("INSERT INTO channels VALUES ('remove', 'DMXAPI', 'openai', 'https://www.dmxapi.cn/v1/')"))
        await session.execute(text("INSERT INTO channel_models VALUES ('keep-model-a', 'keep', 'model-a', 'model-a')"))
        await session.execute(text("INSERT INTO channel_models VALUES ('remove-model-a', 'remove', 'model-a', 'model-a')"))
        await session.execute(text("INSERT INTO channel_models VALUES ('remove-model-b', 'remove', 'model-b', 'model-b')"))
        await session.execute(text("INSERT INTO model_providers VALUES ('provider-a', 'remove', 'remove-model-a', 'model-a')"))
        await session.execute(text("INSERT INTO model_providers VALUES ('provider-a-null', 'remove', NULL, 'model-a')"))
        await session.execute(text("INSERT INTO model_providers VALUES ('provider-b', 'remove', 'remove-model-b', 'model-b')"))
        for table_name in ("usage_logs", "channel_cost_logs", "async_tasks", "task_error_logs"):
            await session.execute(text(f"INSERT INTO {table_name} VALUES ('{table_name}-1', 'remove')"))
        await session.commit()

        keep = ChannelRow("keep", "DMXAPI", "openai", "https://www.dmxapi.cn/v1", True, 1, 0, 0, 0, 0, 0)
        remove = ChannelRow("remove", "DMXAPI", "openai", "https://www.dmxapi.cn/v1/", True, 2, 0, 0, 0, 0, 0)
        counts = await _merge_channel(session, keep=keep, remove=remove)
        await session.commit()

        assert counts["deleted_channels"] == 1
        assert counts["merged_models"] == 1
        assert counts["moved_models"] == 1
        assert (await session.execute(text("SELECT count(*) FROM channels WHERE id = 'remove'"))).scalar_one() == 0
        assert (await session.execute(text("SELECT channel_id FROM channel_models WHERE id = 'remove-model-b'"))).scalar_one() == "keep"
        assert (await session.execute(text("SELECT count(*) FROM channel_models WHERE id = 'remove-model-a'"))).scalar_one() == 0
        provider_rows = (await session.execute(text("SELECT id, channel_id, channel_model_id FROM model_providers ORDER BY id"))).all()
        assert provider_rows == [
            ("provider-a", "keep", "keep-model-a"),
            ("provider-a-null", "keep", "keep-model-a"),
            ("provider-b", "keep", "remove-model-b"),
        ]
        for table_name in ("usage_logs", "channel_cost_logs", "async_tasks", "task_error_logs"):
            assert (await session.execute(text(f"SELECT channel_id FROM {table_name}"))).scalar_one() == "keep"

    await engine.dispose()
