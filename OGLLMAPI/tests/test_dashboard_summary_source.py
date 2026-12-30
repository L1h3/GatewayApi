from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_summary_reports_active_media_tasks_from_async_tasks():
    source = (ROOT / "app/api/admin/billing.py").read_text(encoding="utf-8")

    assert "active_media_task_count" in source
    assert "AsyncTask.task_type.in_(MEDIA_TASK_TYPES)" in source
    assert "AsyncTask.status.in_(ACTIVE_MEDIA_STATUSES)" in source


def test_dashboard_summary_accepts_explicit_date_ranges():
    source = (ROOT / "app/api/admin/billing.py").read_text(encoding="utf-8")

    assert "def _dashboard_range_window" in source
    assert "start_date: datetime | None = None" in source
    assert "end_date: datetime | None = None" in source
    assert "UsageLog.created_at < range_end" in source


def test_org_dashboard_reminders_use_alert_configuration():
    source = (ROOT / "app/api/admin/billing.py").read_text(encoding="utf-8")

    assert '"org_reminders": org_reminders' in source
    assert 'SystemConfig).where(SystemConfig.key == "alert_low_balance_enabled")' in source
    assert 'SystemConfig).where(SystemConfig.key == "alert_low_balance")' in source
    assert '"type": "org_low_balance"' in source
