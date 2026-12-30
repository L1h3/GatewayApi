#!/usr/bin/env python3
"""Merge duplicate channels that share the same name and API base URL.

By default this script only prints a dry-run plan. Run with ``--apply`` from an
environment that has ``DATABASE_URL`` configured to update the database.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import async_session, engine


@dataclass
class ChannelRow:
    id: str
    name: str
    provider: str
    base_url: str
    is_active: bool
    model_count: int
    provider_binding_count: int
    usage_count: int
    cost_count: int
    task_count: int
    error_count: int

    @property
    def reference_score(self) -> tuple[int, int, int, int, int, int]:
        return (
            self.provider_binding_count,
            self.usage_count,
            self.cost_count,
            self.task_count,
            self.error_count,
            self.model_count,
        )


DUPLICATE_GROUPS_SQL = text(
    """
    SELECT lower(btrim(name)) AS name_key,
           lower(rtrim(btrim(base_url), '/')) AS base_url_key,
           min(name) AS sample_name,
           min(base_url) AS sample_base_url,
           count(*) AS duplicate_count,
           array_agg(id::text ORDER BY id) AS channel_ids
    FROM channels
    GROUP BY 1, 2
    HAVING count(*) > 1
    ORDER BY sample_name, sample_base_url
    """
)

DUPLICATE_CHANNEL_IDS_SQL = text(
    """
    SELECT id, name, provider, base_url, is_active
    FROM channels
    WHERE lower(btrim(name)) = :name_key
      AND lower(rtrim(btrim(base_url), '/')) = :base_url_key
    ORDER BY id
    """
)


CHANNELS_FOR_GROUP_SQL = text(
    """
    WITH target_channels AS MATERIALIZED (
        SELECT c.id, c.name, c.provider, c.base_url, c.is_active, c.created_at
        FROM channels c
        WHERE lower(btrim(c.name)) = :name_key
          AND lower(rtrim(btrim(c.base_url), '/')) = :base_url_key
    ),
    model_counts AS (
        SELECT cm.channel_id, count(*) AS count
        FROM channel_models cm
        JOIN target_channels tc ON tc.id = cm.channel_id
        GROUP BY cm.channel_id
    ),
    provider_counts AS (
        SELECT mp.channel_id, count(*) AS count
        FROM model_providers mp
        JOIN target_channels tc ON tc.id = mp.channel_id
        GROUP BY mp.channel_id
    ),
    usage_counts AS (
        SELECT ul.channel_id, count(*) AS count
        FROM usage_logs ul
        JOIN target_channels tc ON tc.id = ul.channel_id
        GROUP BY ul.channel_id
    ),
    cost_counts AS (
        SELECT ccl.channel_id, count(*) AS count
        FROM channel_cost_logs ccl
        JOIN target_channels tc ON tc.id = ccl.channel_id
        GROUP BY ccl.channel_id
    ),
    task_counts AS (
        SELECT at.channel_id, count(*) AS count
        FROM async_tasks at
        JOIN target_channels tc ON tc.id = at.channel_id
        GROUP BY at.channel_id
    ),
    error_counts AS (
        SELECT tel.channel_id, count(*) AS count
        FROM task_error_logs tel
        JOIN target_channels tc ON tc.id = tel.channel_id
        GROUP BY tel.channel_id
    )
    SELECT tc.id,
           tc.name,
           tc.provider,
           tc.base_url,
           tc.is_active,
           coalesce(mc.count, 0) AS model_count,
           coalesce(pc.count, 0) AS provider_binding_count,
           coalesce(uc.count, 0) AS usage_count,
           coalesce(cc.count, 0) AS cost_count,
           coalesce(ac.count, 0) AS task_count,
           coalesce(ec.count, 0) AS error_count
    FROM target_channels tc
    LEFT JOIN model_counts mc ON mc.channel_id = tc.id
    LEFT JOIN provider_counts pc ON pc.channel_id = tc.id
    LEFT JOIN usage_counts uc ON uc.channel_id = tc.id
    LEFT JOIN cost_counts cc ON cc.channel_id = tc.id
    LEFT JOIN task_counts ac ON ac.channel_id = tc.id
    LEFT JOIN error_counts ec ON ec.channel_id = tc.id
    ORDER BY provider_binding_count DESC,
             usage_count DESC,
             cost_count DESC,
             task_count DESC,
             error_count DESC,
             model_count DESC,
             tc.is_active DESC,
             tc.created_at ASC
    """
)


# When the legacy channels heap has inconsistent visibility, the normalized
# predicate can return fewer rows than the duplicate-group scan. Re-read the
# exact ids found by that scan, without relying on the expression index.
CHANNELS_BY_IDS_SQL = text(
    """
    SELECT id, name, provider, base_url, is_active
    FROM channels
    WHERE id::text = ANY(:channel_ids)
    ORDER BY id
    """
)


CHANNEL_MODELS_SQL = text(
    """
    SELECT id, model_name, upstream_model
    FROM channel_models
    WHERE channel_id = :channel_id
    ORDER BY model_name, upstream_model, id
    """
)


MATCHING_CHANNEL_MODEL_SQL = text(
    """
    SELECT id
    FROM channel_models
    WHERE channel_id = :channel_id
      AND lower(trim(model_name)) = lower(trim(:model_name))
    ORDER BY id
    LIMIT 1
    """
)


CREATE_CHANNEL_IDENTITY_INDEX_SQL = text(
    """
    CREATE UNIQUE INDEX IF NOT EXISTS uq_channels_identity_name_base_url
    ON channels (lower(btrim(name)), lower(rtrim(btrim(base_url), '/')))
    """
)


def _row_to_channel(row: Any) -> ChannelRow:
    mapping = row._mapping
    return ChannelRow(
        id=mapping["id"],
        name=mapping["name"],
        provider=mapping["provider"],
        base_url=mapping["base_url"],
        is_active=bool(mapping["is_active"]),
        model_count=int(mapping["model_count"] or 0),
        provider_binding_count=int(mapping["provider_binding_count"] or 0),
        usage_count=int(mapping["usage_count"] or 0),
        cost_count=int(mapping["cost_count"] or 0),
        task_count=int(mapping["task_count"] or 0),
        error_count=int(mapping["error_count"] or 0),
    )


def _choose_canonical(channels: list[ChannelRow]) -> ChannelRow:
    return sorted(
        channels,
        key=lambda channel: (
            channel.reference_score,
            channel.is_active,
        ),
        reverse=True,
    )[0]


async def _fetch_duplicate_groups(session) -> list[dict[str, Any]]:
    result = await session.execute(DUPLICATE_GROUPS_SQL)
    return [dict(row._mapping) for row in result.all()]


async def _fetch_channels_for_group(session, group: dict[str, Any]) -> list[ChannelRow]:
    result = await session.execute(
        CHANNELS_FOR_GROUP_SQL,
        {"name_key": group["name_key"], "base_url_key": group["base_url_key"]},
    )
    channels = [_row_to_channel(row) for row in result.all()]
    if len(channels) >= int(group["duplicate_count"]):
        return channels

    # The first scan already observed every duplicate id. Use those ids as the
    # source of truth when a damaged/legacy heap makes the normalized lookup
    # omit one of the rows.
    result = await session.execute(
        CHANNELS_BY_IDS_SQL,
        {"channel_ids": [str(channel_id) for channel_id in group["channel_ids"]]},
    )
    by_id = {str(channel.id): channel for channel in channels}
    for row in result.all():
        mapping = row._mapping
        channel = ChannelRow(
            id=mapping["id"],
            name=mapping["name"],
            provider=mapping["provider"],
            base_url=mapping["base_url"],
            is_active=bool(mapping["is_active"]),
            model_count=0,
            provider_binding_count=0,
            usage_count=0,
            cost_count=0,
            task_count=0,
            error_count=0,
        )
        by_id[str(channel.id)] = channel
    return [by_id[channel_id] for channel_id in group["channel_ids"] if channel_id in by_id]


def _print_plan(groups: list[dict[str, Any]], grouped_channels: list[tuple[dict[str, Any], list[ChannelRow], ChannelRow]]) -> None:
    if not groups:
        print("No duplicate channel identities found.")
        return

    print(f"Found {len(groups)} duplicate channel identity group(s):")
    for group, channels, keep in grouped_channels:
        print(
            f"\n- {group['sample_name']} | {group['sample_base_url']} "
            f"({group['duplicate_count']} rows)"
        )
        print(f"  keep:   {keep.id} models={keep.model_count} bindings={keep.provider_binding_count} usage={keep.usage_count} cost={keep.cost_count}")
        for channel in channels:
            if channel.id == keep.id:
                continue
            print(
                "  merge:  "
                f"{channel.id} models={channel.model_count} bindings={channel.provider_binding_count} "
                f"usage={channel.usage_count} cost={channel.cost_count}"
            )


async def _merge_channel(session, *, keep: ChannelRow, remove: ChannelRow) -> dict[str, int]:
    counts = {
        "moved_models": 0,
        "merged_models": 0,
        "model_provider_updates": 0,
        "usage_updates": 0,
        "cost_updates": 0,
        "task_updates": 0,
        "error_updates": 0,
        "deleted_channels": 0,
    }

    model_rows = (await session.execute(CHANNEL_MODELS_SQL, {"channel_id": remove.id})).all()
    for row in model_rows:
        model = row._mapping
        matching_id = (
            await session.execute(
                MATCHING_CHANNEL_MODEL_SQL,
                {"channel_id": keep.id, "model_name": model["model_name"]},
            )
        ).scalar_one_or_none()

        if matching_id:
            result = await session.execute(
                text(
                    """
                    UPDATE model_providers
                    SET channel_id = :keep_channel_id,
                        channel_model_id = :keep_model_id
                    WHERE channel_model_id = :remove_model_id
                    """
                ),
                {
                    "keep_channel_id": keep.id,
                    "keep_model_id": matching_id,
                    "remove_model_id": model["id"],
                },
            )
            counts["model_provider_updates"] += result.rowcount or 0
            result = await session.execute(
                text(
                    """
                    UPDATE model_providers
                    SET channel_id = :keep_channel_id,
                        channel_model_id = :keep_model_id
                    WHERE channel_id = :remove_channel_id
                      AND channel_model_id IS NULL
                      AND upstream_model = :upstream_model
                    """
                ),
                {
                    "keep_channel_id": keep.id,
                    "keep_model_id": matching_id,
                    "remove_channel_id": remove.id,
                    "upstream_model": model["upstream_model"],
                },
            )
            counts["model_provider_updates"] += result.rowcount or 0
            await session.execute(
                text("DELETE FROM channel_models WHERE id = :model_id"),
                {"model_id": model["id"]},
            )
            counts["merged_models"] += 1
        else:
            result = await session.execute(
                text("UPDATE channel_models SET channel_id = :keep_id WHERE id = :model_id"),
                {"keep_id": keep.id, "model_id": model["id"]},
            )
            counts["moved_models"] += result.rowcount or 0
            result = await session.execute(
                text(
                    """
                    UPDATE model_providers
                    SET channel_id = :keep_channel_id
                    WHERE channel_model_id = :model_id
                    """
                ),
                {"keep_channel_id": keep.id, "model_id": model["id"]},
            )
            counts["model_provider_updates"] += result.rowcount or 0

    result = await session.execute(
        text("UPDATE model_providers SET channel_id = :keep_id WHERE channel_id = :remove_id"),
        {"keep_id": keep.id, "remove_id": remove.id},
    )
    counts["model_provider_updates"] += result.rowcount or 0

    for table_name, counter in (
        ("usage_logs", "usage_updates"),
        ("channel_cost_logs", "cost_updates"),
        ("async_tasks", "task_updates"),
        ("task_error_logs", "error_updates"),
    ):
        result = await session.execute(
            text(f"UPDATE {table_name} SET channel_id = :keep_id WHERE channel_id = :remove_id"),
            {"keep_id": keep.id, "remove_id": remove.id},
        )
        counts[counter] += result.rowcount or 0

    result = await session.execute(
        text("DELETE FROM channels WHERE id = :remove_id"),
        {"remove_id": remove.id},
    )
    counts["deleted_channels"] += result.rowcount or 0
    return counts


async def _create_unique_index(session) -> None:
    await session.execute(CREATE_CHANNEL_IDENTITY_INDEX_SQL)


async def _rewrite_channels_table() -> None:
    """Repair stale/corrupt HOT chains before building the expression index.

    VACUUM FULL must run outside a transaction and takes an exclusive table
    lock. This is a one-time repair for the legacy channels table.
    """
    async with engine.connect() as conn:
        autocommit = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await autocommit.execute(text("VACUUM (FULL, ANALYZE) channels"))


async def _remove_unreferenced_identity_duplicates(session, grouped_channels) -> int:
    """Remove orphan duplicate rows that a normal channel lookup can miss.

    The legacy channels heap has previously exposed inconsistent visibility:
    the grouping scan saw two rows while the detail lookup returned one. A
    direct identity delete is safe for the remaining orphan row and lets the
    unique index be built without touching a channel that still has data.
    """
    removed = 0
    for group, _, keep in grouped_channels:
        result = await session.execute(
            text(
                """
                DELETE FROM channels c
                WHERE c.id <> :keep_id
                  AND lower(btrim(c.name)) = :name_key
                  AND lower(rtrim(btrim(c.base_url), '/')) = :base_url_key
                  AND NOT EXISTS (SELECT 1 FROM channel_models x WHERE x.channel_id = c.id)
                  AND NOT EXISTS (SELECT 1 FROM model_providers x WHERE x.channel_id = c.id)
                  AND NOT EXISTS (SELECT 1 FROM usage_logs x WHERE x.channel_id = c.id)
                  AND NOT EXISTS (SELECT 1 FROM channel_cost_logs x WHERE x.channel_id = c.id)
                  AND NOT EXISTS (SELECT 1 FROM async_tasks x WHERE x.channel_id = c.id)
                  AND NOT EXISTS (SELECT 1 FROM task_error_logs x WHERE x.channel_id = c.id)
                RETURNING c.id
                """
            ),
            {
                "keep_id": keep.id,
                "name_key": group["name_key"],
                "base_url_key": group["base_url_key"],
            },
        )
        removed += len(result.all())
    return removed


async def run(apply: bool, create_index: bool) -> int:
    async with engine.connect() as conn:
        if conn.dialect.name != "postgresql":
            print(f"Unsupported database dialect for this repair script: {conn.dialect.name}")
            return 2

    async with async_session() as session:
        # The channels table previously reported a corrupted HOT chain. Avoid
        # stale index visibility while reconciling duplicate rows; the final
        # VACUUM FULL and unique-index build happen after this heap scan.
        await session.execute(text("SET enable_indexscan = off"))
        await session.execute(text("SET enable_bitmapscan = off"))
        groups = await _fetch_duplicate_groups(session)
        grouped_channels: list[tuple[dict[str, Any], list[ChannelRow], ChannelRow]] = []
        for group in groups:
            channels = await _fetch_channels_for_group(session, group)
            if len(channels) < 2:
                continue
            keep = _choose_canonical(channels)
            grouped_channels.append((group, channels, keep))

        _print_plan(groups, grouped_channels)
        if not apply:
            print("\nDry run only. Re-run with --apply to merge duplicates.")
            return 1 if grouped_channels else 0

        await session.rollback()
        totals: dict[str, int] = {}
        async with session.begin():
            for _, channels, keep in grouped_channels:
                for channel in channels:
                    if channel.id == keep.id:
                        continue
                    counts = await _merge_channel(session, keep=keep, remove=channel)
                    for key, value in counts.items():
                        totals[key] = totals.get(key, 0) + value

        # Re-read raw channel IDs after the merge transaction. This catches
        # stale/inconsistent visibility around a previously damaged heap page
        # before the unique index is built.
        async with session.begin():
            for group, channels, keep in grouped_channels:
                result = await session.execute(
                    DUPLICATE_CHANNEL_IDS_SQL,
                    {"name_key": group["name_key"], "base_url_key": group["base_url_key"]},
                )
                raw_rows = result.mappings().all()
                for raw in raw_rows:
                    if raw["id"] == keep.id:
                        continue
                    fallback = ChannelRow(
                        id=raw["id"],
                        name=raw["name"],
                        provider=raw["provider"],
                        base_url=raw["base_url"],
                        is_active=bool(raw["is_active"]),
                        model_count=0,
                        provider_binding_count=0,
                        usage_count=0,
                        cost_count=0,
                        task_count=0,
                        error_count=0,
                    )
                    counts = await _merge_channel(session, keep=keep, remove=fallback)
                    for key, value in counts.items():
                        totals[key] = totals.get(key, 0) + value

        if create_index:
            # Commit the merge before the table rewrite/index build so an
            # index-repair failure cannot roll back the data deduplication.
            await _rewrite_channels_table()
            async with session.begin():
                orphaned = await _remove_unreferenced_identity_duplicates(session, grouped_channels)
                if orphaned:
                    print(f"  orphan duplicate rows removed: {orphaned}")
                await _create_unique_index(session)

        print("\nApplied repair:")
        for key in sorted(totals):
            print(f"  {key}: {totals[key]}")
        if create_index:
            print("  unique_index: ensured")
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Deduplicate channels by normalized name + base_url.")
    parser.add_argument("--apply", action="store_true", help="write changes to the database")
    parser.add_argument(
        "--no-create-index",
        action="store_true",
        help="do not create the unique channel identity index after applying",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(apply=args.apply, create_index=not args.no_create_index)))


if __name__ == "__main__":
    main()
