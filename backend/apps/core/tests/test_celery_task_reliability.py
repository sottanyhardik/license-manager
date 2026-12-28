"""Celery reliability pins: failures stay visible, long runs are bounded, retries are transient-only."""
import pytest
from django.db import OperationalError

from apps.core import tasks, tasks_materialized_views as mv
from apps.core.sync import tasks as sync_tasks


def test_exchange_rate_failure_is_raised_not_reported_as_success(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("DGFT 403")

    monkeypatch.setattr(tasks, "call_command", boom)
    with pytest.raises(RuntimeError):
        tasks.fetch_exchange_rates.run()


def test_exchange_rate_success_payload_unchanged(monkeypatch):
    monkeypatch.setattr(tasks, "call_command", lambda *a, **k: None)
    assert tasks.fetch_exchange_rates.run() == {"success": True}


@pytest.mark.parametrize("task", [
    tasks.fetch_exchange_rates, mv.refresh_all_views_task, mv.refresh_license_balance_task,
    mv.refresh_item_balance_task, mv.refresh_dashboard_stats_task, mv.check_materialized_view_health,
    sync_tasks.pull_from_peers, sync_tasks.process_media_tasks, sync_tasks.push_changes,
])
def test_task_has_hard_and_soft_time_limits(task):
    assert 0 < task.soft_time_limit < task.time_limit


@pytest.mark.parametrize("task", [
    mv.refresh_all_views_task, mv.refresh_license_balance_task,
    mv.refresh_item_balance_task, mv.refresh_dashboard_stats_task,
])
def test_view_refresh_retries_only_transient_db_errors(task):
    assert task.autoretry_for == (OperationalError,)
    assert task.max_retries == 3


def test_exchange_rate_task_does_not_auto_retry():
    assert not getattr(tasks.fetch_exchange_rates, "autoretry_for", ())


def test_license_tasks_have_limits_and_retry_on_db_errors():
    from django.db import OperationalError

    from apps.license.tasks import process_single_license_task, refresh_item_pivot_snapshot

    for task in (process_single_license_task, refresh_item_pivot_snapshot):
        assert task.soft_time_limit == 600 and task.time_limit == 660
        assert OperationalError in task.autoretry_for
        assert task.max_retries == 3


@pytest.mark.django_db
def test_process_single_license_rolls_back_partial_import():
    from unittest import mock

    from apps.core.models import CompanyModel
    from apps.license.tasks import process_single_license_task

    def boom(data):
        CompanyModel.objects.create(iec="ROLLBACK01", name="x")
        raise ValueError("mid-import failure")

    with mock.patch("scripts.parse_ledger.create_object", side_effect=boom):
        with pytest.raises(ValueError):
            process_single_license_task.run({"lic_no": "X"})
    assert not CompanyModel.objects.filter(iec="ROLLBACK01").exists()
