import argparse
import asyncio
import logging
from typing import Iterable

from sqlalchemy import bindparam, text

from app.core.logging import configure_logging
from app.database import (
    MIGRATION_ADVISORY_LOCK_CLASS_ID,
    MIGRATION_ADVISORY_LOCK_OBJ_ID,
    engine,
)


WATCHED_TABLES = (
    "api_keys",
    "async_tasks",
    "balance_adjustments",
    "channel_cost_logs",
    "channel_models",
    "channels",
    "distribution_revenue_events",
    "distribution_settlement_attachments",
    "distribution_settlements",
    "distribution_sources",
    "feedback_items",
    "feedback_messages",
    "model_providers",
    "payments",
    "published_models",
    "reconciliation_issues",
    "task_error_logs",
    "usage_logs",
    "user_invite_codes",
    "user_invite_relations",
    "user_invite_rewards",
    "users",
)


ACTIVITY_SQL = text(
    """
    SELECT
      pid,
      usename,
      application_name,
      COALESCE(client_addr::text, '') AS client_addr,
      state,
      wait_event_type,
      wait_event,
      EXTRACT(EPOCH FROM (clock_timestamp() - query_start))::int AS query_age_seconds,
      EXTRACT(EPOCH FROM (clock_timestamp() - xact_start))::int AS xact_age_seconds,
      left(regexp_replace(query, '\\s+', ' ', 'g'), 500) AS query
    FROM pg_stat_activity
    WHERE datname = current_database()
      AND pid <> pg_backend_pid()
      AND (
        state = 'active'
        OR state = 'idle in transaction'
        OR wait_event_type IS NOT NULL
        OR query_start < clock_timestamp() - interval '30 seconds'
      )
    ORDER BY query_start NULLS LAST
    """
)


BLOCKERS_SQL = text(
    """
    SELECT
      blocked.pid AS blocked_pid,
      blocked.state AS blocked_state,
      blocked.wait_event_type AS blocked_wait_type,
      blocked.wait_event AS blocked_wait,
      EXTRACT(EPOCH FROM (clock_timestamp() - blocked.query_start))::int AS blocked_age_seconds,
      left(regexp_replace(blocked.query, '\\s+', ' ', 'g'), 300) AS blocked_query,
      blocker.pid AS blocker_pid,
      blocker.state AS blocker_state,
      blocker.application_name AS blocker_application_name,
      COALESCE(blocker.client_addr::text, '') AS blocker_client_addr,
      EXTRACT(EPOCH FROM (clock_timestamp() - blocker.query_start))::int AS blocker_age_seconds,
      left(regexp_replace(blocker.query, '\\s+', ' ', 'g'), 300) AS blocker_query,
      COALESCE(blocked_rel.relname, '') AS relation_name
    FROM pg_stat_activity blocked
    JOIN LATERAL unnest(pg_blocking_pids(blocked.pid)) AS blocking_pid(pid) ON TRUE
    JOIN pg_stat_activity blocker ON blocker.pid = blocking_pid.pid
    LEFT JOIN pg_locks blocked_lock ON blocked_lock.pid = blocked.pid AND NOT blocked_lock.granted
    LEFT JOIN pg_class blocked_rel ON blocked_rel.oid = blocked_lock.relation
    WHERE blocked.datname = current_database()
    ORDER BY blocked.query_start NULLS LAST
    """
)


STALE_LOCK_HOLDERS_SQL = text(
    """
    SELECT DISTINCT
      activity.pid,
      activity.usename,
      activity.application_name,
      COALESCE(activity.client_addr::text, '') AS client_addr,
      activity.state,
      COALESCE(rel.relname, '') AS relation_name,
      EXTRACT(EPOCH FROM (
        clock_timestamp() - COALESCE(activity.xact_start, activity.query_start)
      ))::int AS age_seconds,
      left(regexp_replace(activity.query, '\\s+', ' ', 'g'), 500) AS query
    FROM pg_stat_activity activity
    JOIN pg_locks held_lock ON held_lock.pid = activity.pid AND held_lock.granted
    JOIN pg_class rel ON rel.oid = held_lock.relation
    WHERE activity.datname = current_database()
      AND activity.pid <> pg_backend_pid()
      AND rel.relname IN :watched_tables
      AND COALESCE(activity.xact_start, activity.query_start)
            < clock_timestamp() - make_interval(secs => :min_age_seconds)
      AND (
        activity.state = 'idle in transaction'
        OR activity.wait_event_type IS NOT NULL
        OR activity.application_name ILIKE '%ogllmapi%'
        OR activity.query ILIKE 'autovacuum:%'
        OR activity.query ILIKE '%ALTER TABLE%'
        OR activity.query ILIKE '%CREATE INDEX%'
      )
    ORDER BY age_seconds DESC
    """
).bindparams(bindparam("watched_tables", expanding=True))


TERMINATE_STALE_LOCK_HOLDERS_SQL = text(
    """
    WITH stale AS (
      SELECT DISTINCT activity.pid
      FROM pg_stat_activity activity
      JOIN pg_locks held_lock ON held_lock.pid = activity.pid AND held_lock.granted
      JOIN pg_class rel ON rel.oid = held_lock.relation
      WHERE activity.datname = current_database()
        AND activity.pid <> pg_backend_pid()
        AND rel.relname IN :watched_tables
        AND COALESCE(activity.xact_start, activity.query_start)
              < clock_timestamp() - make_interval(secs => :min_age_seconds)
        AND (
          activity.state = 'idle in transaction'
          OR activity.wait_event_type IS NOT NULL
          OR activity.application_name ILIKE '%ogllmapi%'
          OR activity.query ILIKE 'autovacuum:%'
          OR activity.query ILIKE '%ALTER TABLE%'
          OR activity.query ILIKE '%CREATE INDEX%'
        )
    )
    SELECT pid, pg_terminate_backend(pid) AS terminated
    FROM stale
    ORDER BY pid
    """
).bindparams(bindparam("watched_tables", expanding=True))


MIGRATION_ADVISORY_LOCK_HOLDERS_SQL = text(
    """
    SELECT DISTINCT
      activity.pid,
      activity.usename,
      activity.application_name,
      COALESCE(activity.client_addr::text, '') AS client_addr,
      activity.state,
      EXTRACT(EPOCH FROM (
        clock_timestamp() - COALESCE(activity.xact_start, activity.query_start)
      ))::int AS age_seconds,
      left(regexp_replace(activity.query, '\\s+', ' ', 'g'), 500) AS query
    FROM pg_stat_activity activity
    JOIN pg_locks held_lock ON held_lock.pid = activity.pid AND held_lock.granted
    WHERE activity.datname = current_database()
      AND activity.pid <> pg_backend_pid()
      AND held_lock.locktype = 'advisory'
      AND held_lock.classid = :classid
      AND held_lock.objid = :objid
      AND COALESCE(activity.xact_start, activity.query_start)
            < clock_timestamp() - make_interval(secs => :min_age_seconds)
    ORDER BY age_seconds DESC
    """
)


TERMINATE_MIGRATION_ADVISORY_LOCK_HOLDERS_SQL = text(
    """
    WITH stale AS (
      SELECT DISTINCT activity.pid
      FROM pg_stat_activity activity
      JOIN pg_locks held_lock ON held_lock.pid = activity.pid AND held_lock.granted
      WHERE activity.datname = current_database()
        AND activity.pid <> pg_backend_pid()
        AND held_lock.locktype = 'advisory'
        AND held_lock.classid = :classid
        AND held_lock.objid = :objid
        AND COALESCE(activity.xact_start, activity.query_start)
              < clock_timestamp() - make_interval(secs => :min_age_seconds)
    )
    SELECT pid, pg_terminate_backend(pid) AS terminated
    FROM stale
    ORDER BY pid
    """
)


def _compact(value: object) -> str:
    if value is None:
        return ""
    text_value = str(value)
    return text_value if len(text_value) <= 260 else f"{text_value[:257]}..."


def _log_rows(log: logging.Logger, title: str, rows: Iterable[dict]) -> None:
    rows = list(rows)
    log.info("%s: %s row(s)", title, len(rows))
    for row in rows:
        rendered = ", ".join(f"{key}={_compact(value)!r}" for key, value in row.items())
        log.info("%s: %s", title, rendered)


async def diagnose(
    *,
    terminate_stale_locks: bool,
    min_age_seconds: int,
    advisory_min_age_seconds: int | None = None,
) -> None:
    log = logging.getLogger(__name__)
    advisory_age_seconds = min_age_seconds if advisory_min_age_seconds is None else advisory_min_age_seconds
    async with engine.connect() as conn:
        if conn.dialect.name != "postgresql":
            log.info("DB diagnostics skipped for non-PostgreSQL dialect: %s", conn.dialect.name)
            return

        await conn.execute(text("SET application_name = 'ogllmapi-db-diagnostics'"))
        await conn.execute(text("SET statement_timeout = '15000ms'"))

        activity_rows = (
            await conn.execute(ACTIVITY_SQL)
        ).mappings().all()
        blocker_rows = (
            await conn.execute(BLOCKERS_SQL)
        ).mappings().all()
        stale_rows = (
            await conn.execute(
                STALE_LOCK_HOLDERS_SQL,
                {"watched_tables": WATCHED_TABLES, "min_age_seconds": min_age_seconds},
            )
        ).mappings().all()
        advisory_rows = (
            await conn.execute(
                MIGRATION_ADVISORY_LOCK_HOLDERS_SQL,
                {
                    "classid": MIGRATION_ADVISORY_LOCK_CLASS_ID,
                    "objid": MIGRATION_ADVISORY_LOCK_OBJ_ID,
                    "min_age_seconds": advisory_age_seconds,
                },
            )
        ).mappings().all()

        _log_rows(log, "db_activity", [dict(row) for row in activity_rows])
        _log_rows(log, "db_blockers", [dict(row) for row in blocker_rows])
        _log_rows(log, "db_stale_lock_holders", [dict(row) for row in stale_rows])
        _log_rows(log, "db_migration_advisory_lock_holders", [dict(row) for row in advisory_rows])

        if terminate_stale_locks and stale_rows:
            terminated_rows = (
                await conn.execute(
                    TERMINATE_STALE_LOCK_HOLDERS_SQL,
                    {"watched_tables": WATCHED_TABLES, "min_age_seconds": min_age_seconds},
                )
            ).mappings().all()
            await conn.commit()
            _log_rows(log, "db_terminated_lock_holders", [dict(row) for row in terminated_rows])

        if terminate_stale_locks and advisory_rows:
            terminated_rows = (
                await conn.execute(
                    TERMINATE_MIGRATION_ADVISORY_LOCK_HOLDERS_SQL,
                    {
                        "classid": MIGRATION_ADVISORY_LOCK_CLASS_ID,
                        "objid": MIGRATION_ADVISORY_LOCK_OBJ_ID,
                        "min_age_seconds": advisory_age_seconds,
                    },
                )
            ).mappings().all()
            await conn.commit()
            _log_rows(
                log,
                "db_terminated_migration_advisory_lock_holders",
                [dict(row) for row in terminated_rows],
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Print PostgreSQL lock diagnostics for OGLLMAPI.")
    parser.add_argument("--terminate-stale-locks", action="store_true")
    parser.add_argument("--min-age-seconds", type=int, default=30)
    parser.add_argument("--advisory-min-age-seconds", type=int, default=None)
    args = parser.parse_args()

    configure_logging()
    asyncio.run(
        diagnose(
            terminate_stale_locks=args.terminate_stale_locks,
            min_age_seconds=max(1, args.min_age_seconds),
            advisory_min_age_seconds=(
                None
                if args.advisory_min_age_seconds is None
                else max(0, args.advisory_min_age_seconds)
            ),
        )
    )


if __name__ == "__main__":
    main()
