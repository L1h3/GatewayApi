import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


@pytest_asyncio.fixture
async def db():
    from app.database import Base

    import app.models.alerting  # noqa: F401
    import app.models.api_key  # noqa: F401
    import app.models.channel  # noqa: F401
    import app.models.channel_cost  # noqa: F401
    import app.models.config  # noqa: F401
    import app.models.organization  # noqa: F401
    import app.models.published_model  # noqa: F401
    import app.models.task  # noqa: F401
    import app.models.usage  # noqa: F401
    import app.models.user  # noqa: F401

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()

    await engine.dispose()


@pytest.mark.asyncio
async def test_upsert_alert_event_updates_existing_open_event(db):
    from app.core.alert_events import upsert_alert_event
    from app.models.alerting import AlertEvent

    first = await upsert_alert_event(
        db,
        event_key="channel_status:channel-1",
        category="channel",
        event_type="channel_down",
        level="error",
        title="渠道离线：主渠道",
        detail="连续失败 5 次",
        resource_type="channel",
        resource_id="channel-1",
        resource_name="主渠道",
    )
    await db.flush()

    second = await upsert_alert_event(
        db,
        event_key="channel_status:channel-1",
        category="channel",
        event_type="channel_degraded",
        level="warning",
        title="渠道降级：主渠道",
        detail="连续失败 3 次",
        resource_type="channel",
        resource_id="channel-1",
        resource_name="主渠道",
    )
    await db.flush()

    rows = (await db.execute(select(AlertEvent))).scalars().all()

    assert first.id == second.id
    assert len(rows) == 1
    assert rows[0].event_type == "channel_degraded"
    assert rows[0].level == "warning"
    assert rows[0].trigger_count == 2


@pytest.mark.asyncio
async def test_record_notification_result_persists_status(db):
    from app.core.alert_events import record_notification_result, upsert_alert_event
    from app.models.alerting import AlertNotification

    event = await upsert_alert_event(
        db,
        event_key="rule:rule-1",
        category="quality",
        event_type="rule_triggered",
        level="warning",
        title="告警触发：高错误率",
        detail="错误率超过阈值",
        rule_id="rule-1",
        metric="error_rate",
        metric_value=0.8,
        threshold=0.5,
    )

    record = await record_notification_result(
        db,
        alert_event_id=event.id,
        title="告警触发：高错误率",
        channel_type="dingtalk",
        status="failed",
        dedup_key="alert_rule:rule-1",
        error_message="timeout",
    )
    await db.flush()

    rows = (await db.execute(select(AlertNotification))).scalars().all()

    assert len(rows) == 1
    assert rows[0].id == record.id
    assert rows[0].alert_event_id == event.id
    assert rows[0].status == "failed"
    assert rows[0].error_message == "timeout"


@pytest.mark.asyncio
async def test_rule_trigger_creates_alert_event(db, monkeypatch):
    from app.config import now_shanghai
    from app.core import alert_evaluator
    from app.models.alerting import AlertEvent
    from app.models.config import AlertRule
    from app.models.usage import UsageLog

    async def fake_send_alert(*args, **kwargs):
        return None

    monkeypatch.setattr(alert_evaluator, "send_alert", fake_send_alert)

    rule = AlertRule(
        id="rule-1",
        name="高错误率",
        is_active=True,
        metric="error_rate",
        operator="gte",
        threshold=0.5,
        window_minutes=5,
    )
    db.add(rule)
    now = now_shanghai()
    db.add_all(
        [
            UsageLog(
                id="usage-1",
                request_id="req-1",
                api_key_id="key-1",
                user_id="user-1",
                model="gpt-test",
                upstream_model="gpt-test",
                status="success",
                created_at=now,
            ),
            UsageLog(
                id="usage-2",
                request_id="req-2",
                api_key_id="key-1",
                user_id="user-1",
                model="gpt-test",
                upstream_model="gpt-test",
                status="error",
                created_at=now,
            ),
        ]
    )
    await db.flush()

    triggered = await alert_evaluator._evaluate_rule(db, rule)
    await db.flush()

    event = (
        await db.execute(select(AlertEvent).where(AlertEvent.event_key == "rule:rule-1"))
    ).scalar_one()

    assert triggered is True
    assert event.category == "quality"
    assert event.event_type == "rule_triggered"
    assert event.metric == "error_rate"
    assert event.metric_value == 0.5


@pytest.mark.asyncio
async def test_resolve_missing_active_events_marks_old_snapshot_events_resolved(db):
    from app.core.alert_events import resolve_missing_active_events, upsert_alert_event
    from app.models.alerting import AlertEvent

    stale = await upsert_alert_event(
        db,
        event_key="channel_status:stale",
        source_type="system",
        category="channel",
        event_type="channel_down",
        level="error",
        title="渠道离线：旧渠道",
    )
    current = await upsert_alert_event(
        db,
        event_key="channel_status:current",
        source_type="system",
        category="channel",
        event_type="channel_down",
        level="error",
        title="渠道离线：当前渠道",
    )
    await db.flush()

    resolved = await resolve_missing_active_events(
        db,
        source_type="system",
        categories=["channel"],
        active_event_keys={"channel_status:current"},
    )
    await db.flush()

    rows = (await db.execute(select(AlertEvent))).scalars().all()
    by_key = {row.event_key: row for row in rows}

    assert resolved == 1
    assert by_key[stale.event_key].status == "resolved"
    assert by_key[current.event_key].status == "active"


@pytest.mark.asyncio
async def test_rule_event_resolves_when_rule_no_longer_triggers(db, monkeypatch):
    from app.config import now_shanghai
    from app.core import alert_evaluator
    from app.core.alert_events import upsert_alert_event
    from app.models.alerting import AlertEvent
    from app.models.config import AlertRule
    from app.models.usage import UsageLog

    async def fake_send_alert(*args, **kwargs):
        return None

    monkeypatch.setattr(alert_evaluator, "send_alert", fake_send_alert)

    rule = AlertRule(
        id="rule-resolve",
        name="高错误率",
        is_active=True,
        metric="error_rate",
        operator="gte",
        threshold=0.5,
        window_minutes=5,
    )
    db.add(rule)
    await upsert_alert_event(
        db,
        event_key="rule:rule-resolve",
        source_type="rule",
        category="quality",
        event_type="rule_triggered",
        level="warning",
        title="告警触发：高错误率",
        rule_id="rule-resolve",
    )
    db.add(
        UsageLog(
            id="usage-resolve",
            request_id="req-resolve",
            api_key_id="key-1",
            user_id="user-1",
            model="gpt-test",
            upstream_model="gpt-test",
            status="success",
            created_at=now_shanghai(),
        )
    )
    await db.flush()

    triggered = await alert_evaluator._evaluate_rule(db, rule)
    await db.flush()

    event = (
        await db.execute(select(AlertEvent).where(AlertEvent.event_key == "rule:rule-resolve"))
    ).scalar_one()

    assert triggered is False
    assert event.status == "resolved"
    assert event.resolved_at is not None


@pytest.mark.asyncio
async def test_balance_metric_is_not_accepted_as_custom_alert_rule(db):
    from fastapi import HTTPException

    from app.api.admin.billing import create_alert_rule

    with pytest.raises(HTTPException) as exc_info:
        await create_alert_rule(
            data={
                "name": "重复余额规则",
                "metric": "balance",
                "operator": "lte",
                "threshold": 10,
                "window_minutes": 60,
            },
            db=db,
            _=None,
        )

    assert exc_info.value.status_code == 400
    assert "balance" not in exc_info.value.detail


@pytest.mark.asyncio
async def test_alert_rule_list_hides_legacy_balance_metric_rules(db):
    from app.api.admin.billing import list_alert_rules
    from app.models.config import AlertRule

    db.add_all(
        [
            AlertRule(
                id="rule-visible",
                name="平台错误率过高",
                is_active=True,
                metric="error_rate",
                operator="gte",
                threshold=0.5,
                window_minutes=15,
            ),
            AlertRule(
                id="rule-hidden-balance",
                name="历史余额规则",
                is_active=True,
                metric="balance",
                operator="lte",
                threshold=10,
                window_minutes=60,
            ),
        ]
    )
    await db.flush()

    rows = await list_alert_rules(db=db, _=None)

    assert [row["id"] for row in rows] == ["rule-visible"]


@pytest.mark.asyncio
async def test_legacy_balance_metric_rule_does_not_emit_duplicate_alert_event(db):
    from app.core import alert_evaluator
    from app.models.alerting import AlertEvent
    from app.models.config import AlertRule
    from app.models.organization import Organization

    db.add(
        Organization(
            id="org-low-legacy",
            name="历史低余额组织",
            balance=3,
            is_active=True,
        )
    )
    rule = AlertRule(
        id="rule-balance-legacy",
        name="历史余额自定义规则",
        is_active=True,
        metric="balance",
        operator="lte",
        threshold=10,
        window_minutes=60,
    )
    db.add(rule)
    await db.flush()

    triggered = await alert_evaluator._evaluate_rule(db, rule)
    events = (await db.execute(select(AlertEvent))).scalars().all()

    assert triggered is False
    assert events == []


@pytest.mark.asyncio
async def test_alert_status_includes_independent_low_balance_users(db):
    from app.api.admin.settings import get_alerts_status
    from app.models.alerting import AlertEvent
    from app.models.api_key import ApiKey
    from app.models.organization import Organization
    from app.models.user import User

    db.add(
        Organization(
            id="org-safe",
            name="余额正常组织",
            balance=100,
            is_active=True,
        )
    )
    db.add_all(
        [
            User(
                id="user-low",
                username="low-user",
                email="low-user@example.test",
                hashed_password="x",
                role="user",
                balance=3,
                is_active=True,
            ),
            User(
                id="user-low-second",
                username="second-low-user",
                email="second-low-user@example.test",
                hashed_password="x",
                role="user",
                balance=8,
                is_active=True,
            ),
            User(
                id="user-low-no-key",
                username="low-user-no-key",
                email="low-user-no-key@example.test",
                hashed_password="x",
                role="user",
                balance=3,
                is_active=True,
            ),
            User(
                id="user-zero",
                username="zero-user",
                email="zero-user@example.test",
                hashed_password="x",
                role="user",
                balance=0,
                is_active=True,
            ),
            User(
                id="user-org-low",
                username="org-user-low",
                email="org-user-low@example.test",
                hashed_password="x",
                role="user",
                org_id="org-safe",
                balance=1,
                is_active=True,
            ),
            User(
                id="user-admin-low",
                username="admin-low",
                email="admin-low@example.test",
                hashed_password="x",
                role="super_admin",
                balance=1,
                is_active=True,
            ),
        ]
    )
    db.add_all(
        [
            ApiKey(
                id="key-low-user",
                name="低余额用户密钥",
                key="sk-og-low-user",
                user_id="user-low",
                is_active=True,
            ),
            ApiKey(
                id="key-second-low-user",
                name="第二个低余额用户密钥",
                key="sk-og-second-low-user",
                user_id="user-low-second",
                is_active=True,
            ),
            ApiKey(
                id="key-zero-user",
                name="零余额用户密钥",
                key="sk-og-zero-user",
                user_id="user-zero",
                is_active=True,
            ),
        ]
    )
    await db.flush()

    status = await get_alerts_status(db=db, _=None)
    event = (
        await db.execute(select(AlertEvent).where(AlertEvent.event_key == "user_balance:summary"))
    ).scalar_one()
    individual_events = (
        await db.execute(select(AlertEvent).where(AlertEvent.event_key.like("user_balance:user-%")))
    ).scalars().all()

    assert status["low_balance_users"] == [
        {"id": "user-low", "username": "low-user", "balance": 3.0, "threshold": 10.0},
        {"id": "user-low-second", "username": "second-low-user", "balance": 8.0, "threshold": 10.0},
    ]
    assert individual_events == []
    assert event.category == "balance"
    assert event.event_type == "user_low_balance"
    assert event.resource_type == "user"
    assert event.resource_id is None
    assert event.resource_name == "普通用户余额"
    assert event.metric_value == 3.0
    assert event.title == "普通用户余额不足：2 个用户"


@pytest.mark.asyncio
async def test_alert_status_respects_org_balance_monitor_enabled_switch(db):
    from app.api.admin.settings import get_alerts_status
    from app.models.alerting import AlertEvent
    from app.models.config import SystemConfig
    from app.models.organization import Organization

    db.add(SystemConfig(key="alert_low_balance_enabled", value="false", description="test"))
    db.add(
        Organization(
            id="org-low-disabled",
            name="关闭组织余额告警",
            balance=3,
            is_active=True,
        )
    )
    await db.flush()

    status = await get_alerts_status(db=db, _=None)
    events = (
        await db.execute(select(AlertEvent).where(AlertEvent.event_key.like("org_balance:%")))
    ).scalars().all()

    assert status["low_balance_orgs"] == []
    assert events == []


@pytest.mark.asyncio
async def test_alert_status_respects_user_balance_monitor_enabled_switch(db):
    from app.api.admin.settings import get_alerts_status
    from app.models.alerting import AlertEvent
    from app.models.api_key import ApiKey
    from app.models.config import SystemConfig
    from app.models.user import User

    db.add(SystemConfig(key="alert_user_low_balance_enabled", value="false", description="test"))
    db.add(
        User(
            id="user-low-disabled",
            username="low-disabled",
            email="low-disabled@example.test",
            hashed_password="x",
            role="user",
            balance=3,
            is_active=True,
        )
    )
    db.add(
        ApiKey(
            id="key-low-disabled",
            name="低余额用户密钥",
            key="sk-og-low-disabled",
            user_id="user-low-disabled",
            is_active=True,
        )
    )
    await db.flush()

    status = await get_alerts_status(db=db, _=None)
    events = (
        await db.execute(select(AlertEvent).where(AlertEvent.event_key == "user_balance:summary"))
    ).scalars().all()

    assert status["low_balance_users"] == []
    assert events == []


@pytest.mark.asyncio
async def test_create_recommended_alert_rules_is_idempotent(db):
    from app.core.default_alert_rules import create_recommended_alert_rules
    from app.models.config import AlertRule

    first = await create_recommended_alert_rules(db)
    await db.flush()
    second = await create_recommended_alert_rules(db)
    await db.flush()

    rows = (await db.execute(select(AlertRule))).scalars().all()
    by_name = {row.name: row for row in rows}

    assert first["created_count"] == 4
    assert first["skipped_count"] == 0
    assert second["created_count"] == 0
    assert second["skipped_count"] == 4
    assert len(rows) == 4
    assert by_name["推荐：平台错误率过高"].metric == "error_rate"
    assert by_name["推荐：平台错误率过高"].threshold == 0.5
    assert by_name["推荐：平均延迟严重偏高"].threshold == 30000
    assert by_name["推荐：首 Token 延迟严重偏高"].threshold == 15000
    assert by_name["推荐：请求量突增观察"].is_active is False


@pytest.mark.asyncio
async def test_task_stability_monitor_creates_failed_and_stuck_events(db):
    from datetime import timedelta

    from app.config import now_shanghai
    from app.core.builtin_alert_monitor import evaluate_task_stability_alerts
    from app.models.alerting import AlertEvent
    from app.models.config import SystemConfig
    from app.models.task import AsyncTask

    now = now_shanghai()
    db.add(SystemConfig(
        key="media_task_total_timeout_minutes",
        value="10",
        description="媒体任务总超时分钟数",
    ))
    db.add_all(
        [
            AsyncTask(
                id=f"failed-task-{idx}",
                task_type="video",
                user_id="user-1",
                api_key_id="key-1",
                status="failed",
                model_name="vidu-test",
                error_message="upstream failed",
                created_at=now - timedelta(minutes=idx + 1),
                completed_at=now - timedelta(minutes=idx),
            )
            for idx in range(3)
        ]
        + [
            AsyncTask(
                id="stuck-task",
                task_type="image",
                user_id="user-1",
                api_key_id="key-1",
                status="running",
                model_name="image-test",
                created_at=now - timedelta(minutes=30),
                started_at=now - timedelta(minutes=25),
            )
        ]
    )
    await db.flush()

    result = await evaluate_task_stability_alerts(db, now=now, send_notifications=False)
    await db.flush()

    events = (
        await db.execute(select(AlertEvent).where(AlertEvent.category == "task"))
    ).scalars().all()
    by_key = {event.event_key: event for event in events}

    assert result["active"] == 2
    assert by_key["task_stability:failed_media_tasks"].event_type == "media_task_failures"
    assert by_key["task_stability:failed_media_tasks"].metric == "failed_task_count"
    assert by_key["task_stability:failed_media_tasks"].metric_value == 3
    assert by_key["task_stability:stuck_media_tasks"].event_type == "media_task_stuck"
    assert by_key["task_stability:stuck_media_tasks"].metric == "stuck_task_count"
    assert by_key["task_stability:stuck_media_tasks"].resource_name == "媒体任务"


@pytest.mark.asyncio
async def test_task_stability_monitor_resolves_when_task_risk_disappears(db):
    from app.core.alert_events import upsert_alert_event
    from app.core.builtin_alert_monitor import evaluate_task_stability_alerts
    from app.models.alerting import AlertEvent

    await upsert_alert_event(
        db,
        event_key="task_stability:stuck_media_tasks",
        source_type="system",
        category="task",
        event_type="media_task_stuck",
        level="warning",
        title="媒体任务可能卡住：1 个",
    )
    await db.flush()

    result = await evaluate_task_stability_alerts(db, send_notifications=False)
    await db.flush()

    event = (
        await db.execute(
            select(AlertEvent).where(AlertEvent.event_key == "task_stability:stuck_media_tasks")
        )
    ).scalar_one()

    assert result["resolved"] == 1
    assert event.status == "resolved"


@pytest.mark.asyncio
async def test_system_notification_monitor_creates_webhook_and_heartbeat_events(db):
    from datetime import timedelta

    from app.config import now_shanghai
    from app.core.builtin_alert_monitor import evaluate_system_notification_alerts
    from app.models.alerting import AlertEvent, AlertNotification
    from app.models.config import SystemConfig

    now = now_shanghai()
    db.add(SystemConfig(
        key="alert_monitor_heartbeat_scheduler",
        value=(now - timedelta(minutes=10)).isoformat(),
        description="调度器心跳",
    ))
    db.add(SystemConfig(
        key="alert_monitor_heartbeat_worker",
        value=now.isoformat(),
        description="媒体 worker 心跳",
    ))
    db.add_all(
        [
            AlertNotification(
                title=f"Webhook 失败 {idx}",
                channel_type="feishu",
                status="failed",
                error_message="timeout",
                created_at=now - timedelta(minutes=idx + 1),
            )
            for idx in range(3)
        ]
    )
    await db.flush()

    result = await evaluate_system_notification_alerts(
        db,
        now=now,
        send_notifications=False,
        redis_checker=lambda: (True, "ok"),
    )
    await db.flush()

    events = (
        await db.execute(select(AlertEvent).where(AlertEvent.category.in_(["system", "notification"])))
    ).scalars().all()
    by_key = {event.event_key: event for event in events}

    assert result["active"] == 2
    assert by_key["notification:webhook_failures"].event_type == "webhook_failures"
    assert by_key["notification:webhook_failures"].metric_value == 3
    assert by_key["system_health:scheduler_heartbeat_stale"].event_type == "heartbeat_stale"
    assert "调度器" in by_key["system_health:scheduler_heartbeat_stale"].title
    assert "system_health:worker_heartbeat_stale" not in by_key


@pytest.mark.asyncio
async def test_alert_status_endpoint_includes_builtin_task_and_runtime_events(db, monkeypatch):
    from datetime import timedelta

    from app.api.admin.settings import get_alerts_status
    from app.config import now_shanghai
    from app.core import builtin_alert_monitor
    from app.models.config import SystemConfig
    from app.models.task import AsyncTask

    async def redis_ok():
        return True, "ok"

    monkeypatch.setattr(builtin_alert_monitor, "_default_redis_checker", redis_ok)

    now = now_shanghai()
    db.add(SystemConfig(
        key="media_task_total_timeout_minutes",
        value="10",
        description="媒体任务总超时分钟数",
    ))
    db.add(SystemConfig(
        key="alert_monitor_heartbeat_scheduler",
        value=(now - timedelta(minutes=10)).isoformat(),
        description="调度器心跳",
    ))
    db.add(SystemConfig(
        key="alert_monitor_heartbeat_worker",
        value=now.isoformat(),
        description="媒体 worker 心跳",
    ))
    db.add(
        AsyncTask(
            id="status-stuck-task",
            task_type="video",
            user_id="user-1",
            api_key_id="key-1",
            status="running",
            model_name="vidu-test",
            created_at=now - timedelta(minutes=40),
            started_at=now - timedelta(minutes=30),
        )
    )
    await db.flush()

    status = await get_alerts_status(db=db, _=None)

    alert_by_key = {alert["type"]: alert for alert in status["alerts"]}

    assert "media_task_stuck" in alert_by_key
    assert alert_by_key["media_task_stuck"]["category"] == "task"
    assert "heartbeat_stale" in alert_by_key
    assert alert_by_key["heartbeat_stale"]["category"] == "system"


@pytest.mark.asyncio
async def test_evaluate_all_rules_runs_builtin_monitors(db, monkeypatch):
    from datetime import timedelta

    from app.config import now_shanghai
    from app.core import alert_evaluator, builtin_alert_monitor
    from app.models.alerting import AlertEvent
    from app.models.config import SystemConfig
    from app.models.task import AsyncTask

    class ExistingSession:
        async def __aenter__(self):
            return db

        async def __aexit__(self, exc_type, exc, tb):
            return False

    async def fake_send_alert(*args, **kwargs):
        return None

    async def redis_ok():
        return True, "ok"

    monkeypatch.setattr(alert_evaluator, "async_session", lambda: ExistingSession())
    monkeypatch.setattr(builtin_alert_monitor, "send_alert", fake_send_alert)
    monkeypatch.setattr(builtin_alert_monitor, "_default_redis_checker", redis_ok)

    now = now_shanghai()
    db.add(SystemConfig(
        key="media_task_total_timeout_minutes",
        value="10",
        description="媒体任务总超时分钟数",
    ))
    db.add(SystemConfig(
        key="alert_monitor_heartbeat_scheduler",
        value=now.isoformat(),
        description="调度器心跳",
    ))
    db.add(SystemConfig(
        key="alert_monitor_heartbeat_worker",
        value=now.isoformat(),
        description="媒体 worker 心跳",
    ))
    db.add(
        AsyncTask(
            id="scheduled-stuck-task",
            task_type="video",
            user_id="user-1",
            api_key_id="key-1",
            status="running",
            model_name="vidu-test",
            created_at=now - timedelta(minutes=40),
            started_at=now - timedelta(minutes=30),
        )
    )
    await db.flush()

    triggered = await alert_evaluator.evaluate_all_rules()

    event = (
        await db.execute(
            select(AlertEvent).where(AlertEvent.event_key == "task_stability:stuck_media_tasks")
        )
    ).scalar_one()

    assert triggered == 1
    assert event.status == "active"


@pytest.mark.asyncio
async def test_scheduler_heartbeat_job_records_scheduler_component(monkeypatch):
    from app.core import scheduler

    calls = []

    async def fake_record(component):
        calls.append(component)

    monkeypatch.setattr(scheduler, "record_component_heartbeat_with_session", fake_record)

    await scheduler.alert_monitor_heartbeat_job()

    assert calls == ["scheduler"]


@pytest.mark.asyncio
async def test_media_worker_poll_job_records_worker_heartbeat(monkeypatch):
    from app.core import scheduler

    calls = []

    async def fake_record(component):
        calls.append(("heartbeat", component))

    async def fake_poll():
        calls.append(("poll", None))

    monkeypatch.setattr(scheduler, "record_component_heartbeat_with_session", fake_record)
    monkeypatch.setattr(scheduler, "poll_video_tasks", fake_poll, raising=False)

    await scheduler.media_worker_poll_job()

    assert calls == [("heartbeat", "worker"), ("poll", None)]
