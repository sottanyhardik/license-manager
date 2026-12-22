"""Global Plan All / Plan Active: eligibility, job processing, lock, audit and API."""
from datetime import date, timedelta
from decimal import Decimal
from itertools import count
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import ActivityLog, CompanyModel, HeadSIONNormsModel, PortModel, SionNormClassModel
from apps.license.models import GlobalPlanningJob, GlobalPlanningJobItem, LicenseDetailsModel, LicenseExportItemModel
from apps.license.services import global_planning as gp

User = get_user_model()
_seq = count(1)
OK = {"status": "succeeded", "failures": []}


@pytest.fixture
def world(db):
    company = CompanyModel.objects.create(iec="5234567890", name="Global Exporter")
    port = PortModel.objects.create(code="GLB1", name="Global Port")
    head = HeadSIONNormsModel.objects.create(name="Global head")
    norms = [SionNormClassModel.objects.create(head_norm=head, norm_class=n, is_active=True) for n in ("E132", "A3627")]
    today = timezone.localdate()

    def make(expiry, *, cif="1000.00", norm=0, active=True):
        n = next(_seq)
        lic = LicenseDetailsModel.objects.create(
            license_number=f"GLB-{n:04d}", license_date=today - timedelta(days=400), license_expiry_date=expiry,
            exporter=company, port=port,
        )
        if norm is not None:
            LicenseExportItemModel.objects.create(license=lic, norm_class=norms[norm], cif_fc=Decimal(cif))
        flags = lic.flags
        flags.is_active = active
        flags.save()
        return lic

    return {"make": make, "today": today}


def _ids(operation, today=None):
    return set(gp.scope_queryset(operation, today).values_list("license_number", flat=True))


def _run(operation, runner=None, user=None):
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        job = gp.start_job(operation, user)
    with patch("apps.license.tasks.replan_license_task.run", side_effect=runner or (lambda pk: OK)):
        return gp.run_job(job.pk)


def test_norm_scoped_job_plans_only_licences_of_that_norm(world):
    make, today = world["make"], world["today"]
    a3627, e132, no_norm = make(today, norm=1), make(today, norm=0), make(today, norm=None)
    norm_id = LicenseExportItemModel.objects.get(license=a3627).norm_class_id
    scoped = set(gp.scope_queryset("PLAN_ALL", today, norm_id).values_list("license_number", flat=True))
    assert scoped == {a3627.license_number} and e132.license_number not in scoped and no_norm.license_number not in scoped
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        job = gp.start_job("PLAN_ALL", None, norm_id)
    assert job.total == 1 and job.criteria["sion_id"] == norm_id
    assert list(gp._scope_rows("PLAN_ALL", today, norm_id)) and len(list(gp._scope_rows("PLAN_ALL", today, norm_id))) == 1


def test_plan_all_scope_ignores_expiry_balance_and_norm(world):
    make, today = world["make"], world["today"]
    expired, now_, future = make(today - timedelta(days=5)), make(today), make(today + timedelta(days=5))
    zero, other_norm, no_expiry = make(today, cif="0.00"), make(today, norm=1), make(None)
    assert _ids("PLAN_ALL") == {l.license_number for l in (expired, now_, future, zero, other_norm, no_expiry)}


def test_plan_active_scope_includes_today_future_zero_and_all_norms_but_not_expired(world):
    make, today = world["make"], world["today"]
    expired, now_, future = make(today - timedelta(days=1)), make(today), make(today + timedelta(days=30))
    zero, other_norm, positive = make(today, cif="0.00"), make(future.license_expiry_date, norm=1), make(today, cif="500.00")
    ids = _ids("PLAN_ACTIVE")
    assert expired.license_number not in ids
    assert {l.license_number for l in (now_, future, zero, other_norm, positive)} <= ids


def test_missing_expiry_is_reported_not_assumed_active(world):
    lic = world["make"](None)
    job = _run("PLAN_ACTIVE")
    item = job.items.get(license_id=lic.pk)
    assert (item.status, item.reason) == ("skipped", gp.SKIP_MISSING_EXPIRY)
    assert job.skipped == 1 and job.successful == 0


def test_inactive_non_expired_follows_engine_rule_and_is_reported(world):
    inactive = world["make"](world["today"] + timedelta(days=9), active=False)
    expired_inactive = world["make"](world["today"] - timedelta(days=9), active=False)
    job = _run("PLAN_ALL")
    assert job.items.get(license_id=inactive.pk).reason == gp.SKIP_INACTIVE_NOT_EXPIRED
    assert job.items.get(license_id=expired_inactive.pk).status == "succeeded"  # expired is still planned


def test_zero_balance_licence_is_evaluated_and_counted_not_skipped(world):
    zero = world["make"](world["today"], cif="0.00")
    positive = world["make"](world["today"], cif="750.00")
    job = _run("PLAN_ACTIVE")
    assert job.items.get(license_id=zero.pk).zero_balance is True
    assert job.items.get(license_id=zero.pk).status == "succeeded"
    assert job.items.get(license_id=positive.pk).zero_balance is False
    assert (job.total, job.processed, job.successful, job.zero_balance, job.skipped, job.failed) == (2, 2, 2, 1, 0, 0)
    assert job.status == "succeeded" and job.completed_at and job.active_lock is None


def test_individual_failure_is_tracked_and_batch_continues(world):
    good, bad, also_good = (world["make"](world["today"]) for _ in range(3))

    def runner(pk):
        from apps.license.models import LicenseReplanRequest
        if LicenseReplanRequest.objects.get(pk=pk).license_id == bad.pk:
            raise RuntimeError("boom")
        return OK

    job = _run("PLAN_ALL", runner)
    assert (job.successful, job.failed, job.processed, job.total) == (2, 1, 3, 3)
    assert job.status == "completed_with_errors"
    assert job.error_summary[0]["license_number"] == bad.license_number and "boom" in job.error_summary[0]["error"]
    assert job.items.get(license_id=good.pk).status == job.items.get(license_id=also_good.pk).status == "succeeded"


def test_licence_without_export_items_is_a_documented_skip_not_a_failure(world):
    lic = world["make"](world["today"], norm=None)
    job = _run("PLAN_ALL")
    item = job.items.get(license_id=lic.pk)
    assert (item.status, item.reason) == ("skipped", gp.SKIP_NO_EXPORT_MANIFEST) and job.failed == 0


def test_licence_whose_norms_are_all_inactive_is_skipped_and_never_planned(world):
    inactive = world["make"](world["today"], norm=1)
    active = world["make"](world["today"], norm=0)
    SionNormClassModel.objects.filter(norm_class="A3627").update(is_active=False)
    job = _run("PLAN_ALL")
    assert (job.items.get(license_id=inactive.pk).status, job.items.get(license_id=inactive.pk).reason) == ("skipped", gp.SKIP_NO_ACTIVE_NORM)
    assert job.items.get(license_id=active.pk).status == "succeeded" and job.failed == 0


def test_large_batch_counters_and_idempotent_redelivery(world):
    for _ in range(gp.BATCH_SIZE * 2 + 7):
        world["make"](world["today"])
    calls = []
    job = _run("PLAN_ALL", lambda pk: calls.append(pk) or OK)
    assert (job.total, job.processed, job.successful, job.failed) == (107, 107, 107, 0) and len(calls) == 107
    again = gp.run_job(job.pk)  # re-delivered task: terminal job is untouched
    assert again.status == "succeeded" and len(calls) == 107
    assert job.items.count() == 107


def test_duplicate_concurrent_start_is_blocked_across_both_operations(world):
    world["make"](world["today"])
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        first = gp.start_job("PLAN_ALL")
        with pytest.raises(gp.GlobalPlanningConflict) as conflict:
            gp.start_job("PLAN_ACTIVE")
        with pytest.raises(gp.GlobalPlanningConflict):
            gp.start_job("PLAN_ALL")
    assert conflict.value.job.pk == first.pk
    with patch("apps.license.tasks.replan_license_task.run", return_value=OK):
        gp.run_job(first.pk)
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        assert gp.start_job("PLAN_ACTIVE").pk != first.pk  # lock released after completion


def test_stale_job_is_marked_interrupted_and_releases_lock(world):
    world["make"](world["today"])
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        job = gp.start_job("PLAN_ALL")
    GlobalPlanningJob.objects.filter(pk=job.pk).update(status="running", last_heartbeat=timezone.now() - timedelta(hours=1))
    assert gp.mark_stale_jobs_interrupted() == 1
    job.refresh_from_db()
    assert job.status == "interrupted" and job.active_lock is None and job.error_summary
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        assert gp.start_job("PLAN_ALL").pk != job.pk


def test_audit_record_and_history_preserved(world):
    user = User.objects.create_user(username="audit-mgr", email="a@example.com", password="RoleP@ssw0rd123")
    world["make"](world["today"])
    first = _run("PLAN_ALL", user=user)
    second = _run("PLAN_ACTIVE", user=user)
    assert GlobalPlanningJob.objects.count() == 2 and first.pk != second.pk
    first.refresh_from_db()
    assert first.requested_by_username == "audit-mgr" and first.criteria["cif_balance_filter"] is None
    assert first.criteria["operation"] == "PLAN_ALL" and first.started_at and first.completed_at
    events = list(ActivityLog.objects.filter(module="SION_PLANNING", description__startswith="GLOBAL_PLAN").values_list("description", flat=True))
    assert events.count("GLOBAL_PLAN_STARTED") == 2 and events.count("GLOBAL_PLAN_FINISHED") == 2


def test_no_matching_licences_completes_cleanly(world):
    job = _run("PLAN_ACTIVE")
    assert (job.total, job.processed, job.status) == (0, 0, "succeeded")


def test_planning_does_not_touch_licence_financials(world):
    lic = world["make"](world["today"], cif="0.00")
    before = list(LicenseExportItemModel.objects.filter(license=lic).values_list("cif_fc", flat=True))
    _run("PLAN_ALL")
    assert list(LicenseExportItemModel.objects.filter(license=lic).values_list("cif_fc", flat=True)) == before


# ---------------- API ----------------
def _client(role):
    user = User.objects.create_user(username=f"u-{next(_seq)}", email=f"{next(_seq)}@example.com", password="RoleP@ssw0rd123")
    user.groups.add(Group.objects.get_or_create(name=role)[0])
    client = APIClient(HTTP_HOST="localhost")
    client.force_authenticate(user)
    return client


def test_api_start_status_and_conflict_ignore_ui_filters(world):
    world["make"](world["today"]); world["make"](world["today"] - timedelta(days=3))
    client = _client("LICENSE_MANAGER")
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        response = client.post("/api/sion-planning-rules/plan-all/?sion=1&status=active", {}, format="json")
        assert response.status_code == 202
        assert response.data["operation"] == "PLAN_ALL" and response.data["total"] == 2 and response.data["job_id"]
        again = client.post("/api/sion-planning-rules/plan-active/", {}, format="json")
    assert again.status_code == 409 and again.data["code"] == "GLOBAL_PLANNING_ALREADY_RUNNING"
    status = client.get("/api/sion-planning-rules/global-plan-status/").data["job"]
    assert status["job_id"] == response.data["job_id"] and status["pending"] == 2 and status["is_active"]


def test_api_sion_id_scopes_the_job_and_rejects_bad_values(world):
    make, today = world["make"], world["today"]
    a3627, _e132 = make(today, norm=1), make(today, norm=0)
    norm_id = LicenseExportItemModel.objects.get(license=a3627).norm_class_id
    client = _client("LICENSE_MANAGER")
    assert client.post("/api/sion-planning-rules/plan-all/", {"sion_id": "x"}, format="json").status_code == 400
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        response = client.post("/api/sion-planning-rules/plan-all/", {"sion_id": norm_id}, format="json")
    assert response.status_code == 202 and response.data["total"] == 1


def test_job_verifies_persistence_against_the_database(world):
    from apps.license.models import LicenseItemPlan
    make, today = world["make"], world["today"]
    saved, ghost, none = make(today), make(today), make(today)
    from apps.license.models import LicenseImportItemsModel
    import_item = LicenseImportItemsModel.objects.create(license=saved, serial_number=1, description="Test item", quantity=Decimal("10"))

    def runner(request_id):
        from apps.license.models import LicenseReplanRequest
        lid = LicenseReplanRequest.objects.get(pk=request_id).license_id
        if lid == saved.pk:  # engine says planned AND a line really exists
            LicenseItemPlan.objects.create(license=saved, import_item=import_item, planned_quantity=Decimal("1"), unit_price=Decimal("1"), planned_cif_fc=Decimal("1"),
                                           planned_cif_inr=Decimal("1"), remaining_quantity=Decimal("1"), remaining_cif_fc=Decimal("1"))
            return {**OK, "planned_norms": 1}
        return {**OK, "planned_norms": 1} if lid == ghost.pk else {**OK, "planned_norms": 0}  # ghost: claims a plan, saved nothing

    job = _run("PLAN_ALL", runner)
    by = {i.license_number: i for i in job.items.all()}
    assert by[saved.license_number].status == "succeeded" and by[saved.license_number].reason == ""
    assert by[ghost.license_number].status == "failed" and by[ghost.license_number].reason == "PERSISTENCE_NOT_VERIFIED"
    assert by[none.license_number].status == "succeeded" and by[none.license_number].reason == "NO_PLAN_LINES"
    v = job.criteria["verification"]
    assert v["licences_with_saved_plan"] == 1 and v["saved_plan_lines"] == 1 and v["licences_no_plan_lines"] == 1 and v["persistence_failures"] == 1
    assert job.status == GlobalPlanningJob.STATUS_COMPLETED_WITH_ERRORS
    assert job.criteria["mapping"]["evaluated"] == 1  # one import item on `saved`; counters are persisted on the job


def test_api_requires_manager_role(world):
    viewer = _client("LICENSE_VIEWER")
    assert viewer.post("/api/sion-planning-rules/plan-all/", {}, format="json").status_code == 403
    assert viewer.post("/api/sion-planning-rules/plan-active/", {}, format="json").status_code == 403
    assert viewer.get("/api/sion-planning-rules/global-plan-status/").status_code == 200


def test_licence_with_only_null_norm_items_is_skipped_before_the_worker(world, django_capture_on_commit_callbacks):
    lic = world["make"](world["today"], norm=None)
    LicenseExportItemModel.objects.create(license=lic, norm_class=None, cif_fc=Decimal("10.00"))
    with patch("apps.license.tasks.run_global_planning_job.delay"):
        job = gp.start_job("PLAN_ALL")
    with django_capture_on_commit_callbacks(execute=False):
        gp.run_job(job.pk)  # real replan_license_task, no patching
    job.refresh_from_db()
    item = job.items.get(license_id=lic.pk)
    assert (item.status, item.reason) == ("skipped", gp.SKIP_NO_ACTIVE_NORM), item.error
    assert item.replan_request_id is None


def _queued_snapshots(operation, django_capture_on_commit_callbacks, runner=None):
    calls = []
    with patch("apps.license.tasks.refresh_item_pivot_snapshot.delay", lambda *a: calls.append(a)):
        with django_capture_on_commit_callbacks(execute=True):
            job = _run(operation, runner)
    return job, calls


def test_global_run_refreshes_all_norms_and_each_planned_norm_snapshot(world, django_capture_on_commit_callbacks):
    world["make"](world["today"] + timedelta(days=10), norm=0)
    world["make"](world["today"] + timedelta(days=10), norm=1)
    _job, calls = _queued_snapshots(GlobalPlanningJob.OP_PLAN_ALL, django_capture_on_commit_callbacks)
    assert sorted(c[0] for c in calls) == ["", "A3627", "E132"]
    assert {c[1] for c in calls} == {"GLOBAL_JOB"}


def test_failed_global_run_queues_no_snapshot(world, django_capture_on_commit_callbacks):
    world["make"](world["today"] + timedelta(days=10), norm=0)
    def boom(pk):
        raise RuntimeError("planner down")
    job, calls = _queued_snapshots(GlobalPlanningJob.OP_PLAN_ALL, django_capture_on_commit_callbacks, runner=boom)
    assert job.status == GlobalPlanningJob.STATUS_FAILED and calls == []


def test_mapping_failure_blocks_planning_for_that_licence_only(world):
    bad, good = world["make"](world["today"]), world["make"](world["today"])
    planned = []

    def mapper(license_id, user=None):
        if license_id == bad.pk:
            raise RuntimeError("mapping boom")
        return {}

    def runner(pk):
        from apps.license.models import LicenseReplanRequest
        planned.append(LicenseReplanRequest.objects.get(pk=pk).license_id)
        return OK

    with patch("apps.license.services.product_intelligence.rule_auto_mapping.map_licence_by_rules", mapper):
        job = _run("PLAN_ALL", runner)
    assert planned == [good.pk]
    assert job.items.get(license_id=bad.pk).reason == "MAPPING_FAILED" and job.items.get(license_id=bad.pk).status == "failed"
    assert job.status == "completed_with_errors" and job.criteria["mapping"]["mapping_failed_licences"] == 1


def test_unsaved_mapping_blocks_planning(world):
    lic = world["make"](world["today"])
    planned = []

    def runner(pk):
        planned.append(pk)
        return OK

    gate = {"checked": 1, "verified": 0, "missing": [99]}
    with patch("apps.license.services.product_intelligence.rule_auto_mapping.verify_licence_mapping", lambda license_id: gate):
        job = _run("PLAN_ALL", runner)
    assert planned == [] and job.items.get(license_id=lic.pk).reason == "MAPPING_NOT_PERSISTED"


def test_no_licence_is_planned_until_every_licence_is_mapped_and_verified(world):
    lics = [world["make"](world["today"]) for _ in range(3)]
    events = []

    def mapper(license_id, user=None):
        events.append(("map", license_id))
        return {}

    def runner(pk):
        events.append(("plan", pk))
        return OK

    with patch("apps.license.services.product_intelligence.rule_auto_mapping.map_licence_by_rules", mapper):
        job = _run("PLAN_ALL", runner)
    kinds = [kind for kind, _ in events]
    assert kinds == ["map"] * 3 + ["plan"] * 3
    assert [pk for kind, pk in events if kind == "map"] == sorted(x.pk for x in lics)
    assert job.criteria["phase"] == "DONE" and job.criteria["mapping"]["licences_mapped"] == 3 and job.criteria["mapping_completed_at"]
