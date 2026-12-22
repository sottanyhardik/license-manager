"""Global Plan All / Plan Active.

Scope is chosen here at database level; the per-licence calculation is the existing durable replan
worker (``replan_license_task``), so there is no second planning engine. Every in-scope licence gets one
``GlobalPlanningJobItem`` outcome, so nothing is silently omitted.

Eligibility policy (documented, see ``classify``):
* PLAN_ALL    - every licence, any expiry date, any CIF balance (including zero).
* PLAN_ACTIVE - licences with ``license_expiry_date >= today`` (today in the project timezone), any CIF balance.
  Licences with NO expiry date are never assumed active: they are recorded as skipped (MISSING_EXPIRY_DATE).
* A licence with no export items has no entitlement data to plan: SKIPPED / NO_EXPORT_MANIFEST (never a silent drop).
* The planning engine's existing rule still applies: a non-expired licence whose ``flags.is_active`` is false is
  not planned (SKIPPED / INACTIVE_NOT_EXPIRED). A licence without any SION norm is SKIPPED / NO_SION_NORMS.
* The remaining CIF balance is never used as a filter. It is only recorded (``zero_balance``).
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.license.models import GlobalPlanningJob, GlobalPlanningJobItem, LicenseDetailsModel

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
STALE_AFTER = timedelta(minutes=5)  # a heartbeat is written after every licence, so 5 quiet minutes means a dead worker
MAX_RECORDED_ERRORS = 50

SKIP_MISSING_EXPIRY = "MISSING_EXPIRY_DATE"
SKIP_INACTIVE_NOT_EXPIRED = "INACTIVE_NOT_EXPIRED"
SKIP_NO_SION_NORMS = "NO_SION_NORMS"
SKIP_NO_EXPORT_MANIFEST = "NO_EXPORT_MANIFEST"
SKIP_NO_ACTIVE_NORM = "NO_ACTIVE_NORM"
SKIP_IN_PROGRESS = "REPLAN_ALREADY_IN_PROGRESS"
REASON_NO_PLAN_LINES = "NO_PLAN_LINES"  # succeeded, but no rule produced a line (e.g. CIF exhausted / no match)
REASON_NOT_PERSISTED = "PERSISTENCE_NOT_VERIFIED"


def _active_plan_lines(license_id, sion_id=None):
    from apps.license.models import LicenseItemPlan
    lines = LicenseItemPlan.objects.filter(license_id=license_id, is_active=True, is_deleted=False, is_cancelled=False)
    return lines.filter(planning_rule__sion_id=sion_id) if sion_id else lines


def verification_counts(job) -> dict:
    """Database-derived outcome of a finished job (never taken from the worker's own return values)."""
    from apps.license.models import LicenseItemPlan
    done = job.items.filter(status=GlobalPlanningJobItem.STATUS_SUCCEEDED)
    ids = list(done.values_list("license_id", flat=True))
    lines = LicenseItemPlan.objects.filter(license_id__in=ids, is_active=True, is_deleted=False, is_cancelled=False)
    sion_id = (job.criteria or {}).get("sion_id")
    if sion_id:
        lines = lines.filter(planning_rule__sion_id=sion_id)
    return {
        "licences_processed": job.processed,
        "licences_with_saved_plan": lines.values("license_id").distinct().count(),
        "saved_plan_lines": lines.count(),
        "licences_no_plan_lines": done.filter(reason=REASON_NO_PLAN_LINES).count(),
        "persistence_failures": job.items.filter(reason=REASON_NOT_PERSISTED).count(),
        "zero_balance": job.zero_balance, "skipped": job.skipped, "failed": job.failed,
    }


class GlobalPlanningConflict(Exception):
    """Another global planning job is already active."""

    def __init__(self, job):
        super().__init__(f"Global planning job {job.job_uid} ({job.operation}) is already {job.status}.")
        self.job = job


def scope_queryset(operation: str, today=None, sion_id=None):
    """Licences in scope for ``operation`` (database-level, no balance filter); ``sion_id`` limits to one norm."""
    today = today or timezone.localdate()
    queryset = LicenseDetailsModel.objects.all()
    if sion_id:
        from django.db.models import Exists, OuterRef
        from apps.license.models import LicenseExportItemModel
        queryset = queryset.filter(Exists(LicenseExportItemModel.objects.filter(license_id=OuterRef("pk"), norm_class_id=sion_id)))
    if operation == GlobalPlanningJob.OP_PLAN_ACTIVE:
        # NULL expiry is kept in scope only so it can be reported as skipped, never planned.
        queryset = queryset.filter(Q(license_expiry_date__gte=today) | Q(license_expiry_date__isnull=True))
    elif operation != GlobalPlanningJob.OP_PLAN_ALL:
        raise ValueError(f"Unknown global planning operation: {operation}")
    return queryset


def classify(operation: str, expiry, flags_active, today, has_export=True, has_active_norm=True) -> str:
    """Documented pre-evaluation skip reason, or '' when the licence is sent to the planning engine."""
    if not has_export:
        return SKIP_NO_EXPORT_MANIFEST
    if not has_active_norm:
        return SKIP_NO_ACTIVE_NORM  # only licences with at least one active SION norm are planned
    if operation == GlobalPlanningJob.OP_PLAN_ACTIVE and expiry is None:
        return SKIP_MISSING_EXPIRY
    expired = expiry is not None and expiry < today
    if not flags_active and not expired:
        return SKIP_INACTIVE_NOT_EXPIRED  # engine rule: inactive non-expired licences are not planned
    return ""


def _scope_rows(operation, today, sion_id=None):
    from django.db.models import Exists, OuterRef
    from apps.license.models import LicenseExportItemModel

    return scope_queryset(operation, today, sion_id).annotate(
        has_export=Exists(LicenseExportItemModel.objects.filter(license_id=OuterRef("pk"))),
        has_active_norm=Exists(LicenseExportItemModel.objects.filter(license_id=OuterRef("pk"), norm_class__is_active=True)),
    ).order_by("pk").values_list(
        "pk", "license_number", "license_expiry_date", "flags__is_active", "has_export", "has_active_norm",
    ).iterator(chunk_size=1000)


def _balances(license_ids):
    from apps.license.services.balance_calculator import LicenseBalanceCalculator
    return LicenseBalanceCalculator.calculate_financial_balance_for_licenses(list(license_ids))


def scope_report(today=None) -> dict:
    """Read-only counts for review before any live run."""
    today = today or timezone.localdate()
    report = {
        "today": today.isoformat(), "total_registered": LicenseDetailsModel.objects.count(),
        "expired": LicenseDetailsModel.objects.filter(license_expiry_date__lt=today).count(),
        "missing_expiry": LicenseDetailsModel.objects.filter(license_expiry_date__isnull=True).count(),
        "no_export_manifest": LicenseDetailsModel.objects.filter(export_license__isnull=True).count(),
        "no_sion_norms": LicenseDetailsModel.objects.filter(export_license__isnull=False).exclude(export_license__norm_class__isnull=False).count(),
    }
    for operation in (GlobalPlanningJob.OP_PLAN_ALL, GlobalPlanningJob.OP_PLAN_ACTIVE):
        eligible, skipped = [], {}
        for pk, _number, expiry, flags_active, has_export, has_active_norm in _scope_rows(operation, today):
            reason = classify(operation, expiry, bool(flags_active), today, has_export, has_active_norm)
            if reason:
                skipped[reason] = skipped.get(reason, 0) + 1
            else:
                eligible.append(pk)
        zero = 0
        for start in range(0, len(eligible), 500):
            zero += sum(1 for value in _balances(eligible[start:start + 500]).values() if Decimal(str(value)) <= 0)
        report[operation] = {"eligible": len(eligible), "zero_cif_balance": zero, "skipped": skipped}
    return report


def mark_stale_jobs_interrupted(now=None) -> int:
    """A job whose worker died must not hold the lock forever: mark it interrupted and release it."""
    now = now or timezone.now()
    cutoff = now - STALE_AFTER
    stale = GlobalPlanningJob.objects.filter(status__in=GlobalPlanningJob.ACTIVE_STATUSES).filter(
        Q(last_heartbeat__lt=cutoff) | Q(last_heartbeat__isnull=True, created_on__lt=cutoff),
    )
    count = 0
    for job in stale:
        _refresh_counters(job)
        job.status, job.completed_at, job.active_lock = GlobalPlanningJob.STATUS_INTERRUPTED, now, None
        job.error_summary = [*job.error_summary, {"error": "Worker stopped responding; run marked interrupted. Start a new run to continue."}]
        job.save(update_fields=["status", "completed_at", "active_lock", "error_summary", *_COUNTER_FIELDS, "modified_on"])
        _activity(job, "GLOBAL_PLAN_INTERRUPTED", None)
        count += 1
    return count


def _norm_name(sion_id) -> str:
    from apps.core.models import SionNormClassModel
    return (SionNormClassModel.objects.filter(pk=sion_id).values_list("norm_class", flat=True).first() or "") if sion_id else ""


def start_job(operation: str, user=None, sion_id=None) -> GlobalPlanningJob:
    """Create the job row (taking the database lock) and queue the worker. Raises GlobalPlanningConflict."""
    if operation not in (GlobalPlanningJob.OP_PLAN_ALL, GlobalPlanningJob.OP_PLAN_ACTIVE):
        raise ValueError(f"Unknown global planning operation: {operation}")
    mark_stale_jobs_interrupted()
    today = timezone.localdate()
    total = scope_queryset(operation, today, sion_id).count()
    criteria = {
        "operation": operation, "today": today.isoformat(), "cif_balance_filter": None,
        "expiry_rule": "none" if operation == GlobalPlanningJob.OP_PLAN_ALL else "license_expiry_date >= today",
        "missing_expiry_policy": "reported as skipped; never assumed active" if operation == GlobalPlanningJob.OP_PLAN_ACTIVE else "included",
        "sion_scope": "all norms" if not sion_id else f"norm {sion_id}", "sion_id": sion_id or None,
        "sion": _norm_name(sion_id),
    }
    try:
        with transaction.atomic():
            job = GlobalPlanningJob.objects.create(
                operation=operation, total=total, criteria=criteria, active_lock=GlobalPlanningJob.LOCK_KEY,
                requested_by=user if getattr(user, "pk", None) else None,
                requested_by_username=getattr(user, "username", "") or "",
            )
    except IntegrityError:
        existing = GlobalPlanningJob.objects.filter(active_lock=GlobalPlanningJob.LOCK_KEY).first()
        if existing is None:  # lock released between the failed insert and the lookup
            raise
        raise GlobalPlanningConflict(existing)
    _activity(job, "GLOBAL_PLAN_STARTED", user)
    from apps.license.tasks import run_global_planning_job
    transaction.on_commit(lambda: run_global_planning_job.delay(job.pk))
    return job


_COUNTER_FIELDS = ("total", "processed", "successful", "zero_balance", "skipped", "failed", "last_heartbeat")


def _refresh_counters(job) -> None:
    """Counters are always recounted from the per-licence rows, so they cannot drift."""
    items = job.items.all()
    counts = {status: items.filter(status=status).count() for status in (
        GlobalPlanningJobItem.STATUS_SUCCEEDED, GlobalPlanningJobItem.STATUS_SKIPPED, GlobalPlanningJobItem.STATUS_FAILED,
    )}
    job.total = items.count() or job.total
    job.successful = counts[GlobalPlanningJobItem.STATUS_SUCCEEDED]
    job.skipped = counts[GlobalPlanningJobItem.STATUS_SKIPPED]
    job.failed = counts[GlobalPlanningJobItem.STATUS_FAILED]
    job.processed = job.successful + job.skipped + job.failed
    job.zero_balance = items.filter(status=GlobalPlanningJobItem.STATUS_SUCCEEDED, zero_balance=True).count()
    job.last_heartbeat = timezone.now()


def _materialise_items(job, today) -> None:
    batch = []
    for pk, number, expiry, flags_active, has_export, has_active_norm in _scope_rows(job.operation, today, (job.criteria or {}).get("sion_id")):
        reason = classify(job.operation, expiry, bool(flags_active), today, has_export, has_active_norm)
        batch.append(GlobalPlanningJobItem(
            job=job, license_id=pk, license_number=number or "",
            status=GlobalPlanningJobItem.STATUS_SKIPPED if reason else GlobalPlanningJobItem.STATUS_PENDING,
            reason=reason, processed_at=timezone.now() if reason else None,
        ))
        if len(batch) >= 1000:
            GlobalPlanningJobItem.objects.bulk_create(batch, ignore_conflicts=True)
            batch = []
    if batch:
        GlobalPlanningJobItem.objects.bulk_create(batch, ignore_conflicts=True)


def _beat(job) -> None:
    GlobalPlanningJob.objects.filter(pk=job.pk).update(last_heartbeat=timezone.now())


def _fail_mapping(item, reason, error) -> None:
    item.status, item.reason, item.error, item.processed_at = GlobalPlanningJobItem.STATUS_FAILED, reason, str(error)[:2000], timezone.now()
    item.save(update_fields=["status", "reason", "error", "processed_at"])


def _map_one(item) -> dict:
    """Phase 1 for one licence: map its import items with the planning rules. A failure marks the licence failed (never planned)."""
    from apps.license.services.product_intelligence.rule_auto_mapping import map_licence_by_rules
    try:
        mapping = dict(map_licence_by_rules(item.license_id))
    except Exception as exc:  # noqa: BLE001 - recorded on the licence row; other licences continue
        logger.exception("global_plan_rule_mapping_failed license=%s", item.license_id)
        _fail_mapping(item, "MAPPING_FAILED", exc)
        return {"errors": 1, "mapping_failed_licences": 1, "licences_mapped": 1}
    failed = bool(mapping.get("errors"))
    if failed:
        _fail_mapping(item, "MAPPING_FAILED", f"{mapping['errors']} import item identity(ies) could not be mapped")
    mapping.update(licences_mapped=1, mapping_failed_licences=int(failed))
    return mapping


def _verify_mappings(job) -> dict:
    """Phase C: re-read every still-pending licence's mappings from the database; unsaved ones fail the licence."""
    from apps.license.services.product_intelligence.rule_auto_mapping import verify_licence_mapping
    out = Counter()
    for item in job.items.filter(status=GlobalPlanningJobItem.STATUS_PENDING).order_by("pk").iterator():
        _beat(job)
        gate = verify_licence_mapping(item.license_id)
        out["mappings_checked"] += gate["checked"]
        out["mappings_persisted"] += gate["verified"]
        if gate["missing"]:
            out["mapping_failed_licences"] += 1
            _fail_mapping(item, "MAPPING_NOT_PERSISTED",
                          f"{len(gate['missing'])} rule-matched import item(s) have no saved mapping: {gate['missing'][:20]}")
    return dict(out)


def _set_phase(job, phase, **extra) -> None:
    job.criteria = {**(job.criteria or {}), "phase": phase, **extra}
    job.save(update_fields=["criteria", "modified_on"])


def _plan_one(job, item, balance) -> None:
    """Phase 2 for one licence: plan from the saved mappings (the licence passed the mapping gate)."""
    from apps.license.services.replan_requests import request_license_replan
    from apps.license.tasks import replan_license_task
    from apps.license.models import LicenseReplanRequest

    item.zero_balance = Decimal(str(balance)) <= 0
    try:
        request = request_license_replan(
            license_id=item.license_id, reason=f"global_{job.operation.lower()}", dispatch=False,
        )
        item.replan_request_id = request.pk
        result = replan_license_task.run(request.pk)
        if result.get("idempotent"):  # a worker already ran this request: use its stored result, not the empty stub
            request.refresh_from_db()
            result = {**(request.result or {}), "status": request.status}
        status = result.get("status")
        if status == LicenseReplanRequest.STATUS_SUCCEEDED and result.get("planning_not_applicable"):
            item.status, item.reason = GlobalPlanningJobItem.STATUS_SKIPPED, SKIP_NO_SION_NORMS
        elif status in (LicenseReplanRequest.STATUS_SUCCEEDED, LicenseReplanRequest.STATUS_SUPERSEDED) and not result.get("failures"):
            item.status = GlobalPlanningJobItem.STATUS_SUCCEEDED
            item.reason = "SUPERSEDED_REQUEUED" if status == LicenseReplanRequest.STATUS_SUPERSEDED else ""
            if status == LicenseReplanRequest.STATUS_SUCCEEDED:
                # A returned task is not proof of a saved plan: check the database.
                if not result.get("planned_norms"):
                    item.reason = REASON_NO_PLAN_LINES
                elif not _active_plan_lines(item.license_id).exists():
                    item.status, item.reason = GlobalPlanningJobItem.STATUS_FAILED, REASON_NOT_PERSISTED
                    item.error = "The engine reported a planned norm but no active plan line exists for this licence."
        elif status in (LicenseReplanRequest.STATUS_RUNNING, LicenseReplanRequest.STATUS_QUEUED, LicenseReplanRequest.STATUS_PENDING):
            item.status, item.reason = GlobalPlanningJobItem.STATUS_SKIPPED, SKIP_IN_PROGRESS
        else:
            item.status, item.reason = GlobalPlanningJobItem.STATUS_FAILED, "PLANNING_FAILED"
            item.error = str(result.get("error") or result.get("failures") or status)[:2000]
    except Exception as exc:  # one licence must never stop the batch; the error is recorded, not swallowed
        logger.exception("global_plan_licence_failed job=%s license=%s", job.pk, item.license_id)
        item.status, item.reason, item.error = GlobalPlanningJobItem.STATUS_FAILED, type(exc).__name__, str(exc)[:2000]
    item.processed_at = timezone.now()
    item.save(update_fields=["status", "reason", "error", "zero_balance", "replan_request_id", "processed_at"])


def run_job(job_id: int) -> GlobalPlanningJob:
    """Worker body. Idempotent: only pending items are processed, so a re-delivery resumes where it stopped."""
    job = GlobalPlanningJob.objects.get(pk=job_id)
    if job.status not in GlobalPlanningJob.ACTIVE_STATUSES:
        return job
    today = timezone.localdate()
    try:
        job.status, job.started_at = GlobalPlanningJob.STATUS_RUNNING, job.started_at or timezone.now()
        job.save(update_fields=["status", "started_at", "modified_on"])
        if not job.items.exists():
            _materialise_items(job, today)
        _refresh_counters(job)
        job.save(update_fields=[*_COUNTER_FIELDS, "modified_on"])
        if (job.criteria or {}).get("phase") != "PLANNING":
            # PHASE 1 - map EVERY eligible licence first, then verify from the database; only then plan anything.
            _set_phase(job, "MAPPING")
            totals, last = Counter(), 0
            while True:
                batch = list(job.items.filter(status=GlobalPlanningJobItem.STATUS_PENDING, pk__gt=last).order_by("pk")[:BATCH_SIZE])
                if not batch:
                    break
                for item in batch:
                    totals.update(_map_one(item))
                    _beat(job)
                last = batch[-1].pk
                job.criteria = {**(job.criteria or {}), "mapping_progress": {"done": totals["licences_mapped"], "total": job.total}}
                job.last_heartbeat = timezone.now()
                job.save(update_fields=["criteria", "last_heartbeat", "modified_on"])
            _set_phase(job, "MAPPING_VERIFICATION")
            totals.update(_verify_mappings(job))
            _refresh_counters(job)
            _set_phase(job, "PLANNING", mapping=dict(totals), mapping_completed_at=timezone.now().isoformat())
        # PHASE 2 - replan the licences that passed the mapping gate, one by one in pk order.
        while True:
            batch = list(job.items.filter(status=GlobalPlanningJobItem.STATUS_PENDING).order_by("pk")[:BATCH_SIZE])
            if not batch:
                break
            balances = _balances(item.license_id for item in batch)
            for item in batch:
                _plan_one(job, item, balances.get(item.license_id, Decimal("0")))
                _beat(job)
            _refresh_counters(job)
            job.save(update_fields=[*_COUNTER_FIELDS, "modified_on"])
        _finish(job)
    except Exception as exc:
        logger.exception("global_plan_job_failed job=%s", job.pk)
        _refresh_counters(job)
        job.error_summary = [*job.error_summary, {"error": f"{type(exc).__name__}: {exc}"}]
        _finish(job, force_failed=True)
    return job


def _finish(job, force_failed=False) -> None:
    _refresh_counters(job)
    errors = list(job.items.filter(status=GlobalPlanningJobItem.STATUS_FAILED).values(
        "license_number", "reason", "error")[:MAX_RECORDED_ERRORS])
    job.error_summary = [*job.error_summary, *errors]
    if force_failed or (job.failed and not job.successful):
        job.status = GlobalPlanningJob.STATUS_FAILED
    elif job.failed:
        job.status = GlobalPlanningJob.STATUS_COMPLETED_WITH_ERRORS
    else:
        job.status = GlobalPlanningJob.STATUS_SUCCEEDED
    job.completed_at, job.active_lock = timezone.now(), None
    job.criteria = {**(job.criteria or {}), "phase": "DONE", "verification": verification_counts(job)}
    job.save(update_fields=["status", "completed_at", "active_lock", "error_summary", "criteria", *_COUNTER_FIELDS, "modified_on"])
    _activity(job, "GLOBAL_PLAN_FINISHED", None)
    if job.status != GlobalPlanningJob.STATUS_FAILED:
        from apps.license.models import LicenseExportItemModel
        from apps.license.services.item_pivot_snapshot import schedule_snapshot
        norms = LicenseExportItemModel.objects.filter(
            license_id__in=job.items.values("license_id"), norm_class__isnull=False,
        ).values_list("norm_class__norm_class", flat=True).distinct()
        # "" = all norms; the Planning panel reads one row per norm, so refresh each planned norm too.
        for norm in ("", *sorted(set(norms))):
            schedule_snapshot(norm, source="GLOBAL_JOB", source_ref=str(job.job_uid))


def _activity(job, event, user) -> None:
    from apps.core.models import ActivityLog
    try:
        ActivityLog.objects.create(
            user=user if getattr(user, "pk", None) else None, username=getattr(user, "username", "") or job.requested_by_username,
            action=ActivityLog.ACTION_UPDATE, module="SION_PLANNING", resource_id=str(job.pk), description=event,
            endpoint="global-planning", method="POST", status_code=200,
            extra={"event": event, "job_uid": str(job.job_uid), "operation": job.operation, "status": job.status,
                   "criteria": job.criteria, "total": job.total, "successful": job.successful,
                   "zero_balance": job.zero_balance, "skipped": job.skipped, "failed": job.failed},
        )
    except Exception:  # audit-log failure must not stop planning; the job row itself is the primary audit record
        logger.exception("global_plan_activity_log_failed job=%s event=%s", job.pk, event)


def _progress(job) -> float:
    if not job.total:
        return 100.0 if job.completed_at else 0.0
    phase = (job.criteria or {}).get("phase")
    if phase in ("MAPPING", "MAPPING_VERIFICATION"):  # mapping is the first half of the work
        return round(((job.criteria or {}).get("mapping_progress") or {}).get("done", 0) * 50 / job.total, 1)
    if phase == "PLANNING":
        return round(50 + job.processed * 50 / job.total, 1) if job.processed else 50.0
    return round(job.processed * 100 / job.total, 1)


def job_payload(job) -> dict:
    pending = max(job.total - job.processed, 0)
    return {
        "job_id": job.pk, "job_uid": str(job.job_uid), "operation": job.operation, "status": job.status,
        "total": job.total, "processed": job.processed, "successful": job.successful, "zero_balance": job.zero_balance,
        "skipped": job.skipped, "failed": job.failed, "pending": pending,
        "progress_percent": _progress(job),
        "requested_by": job.requested_by_username, "criteria": job.criteria,
        "started_at": job.started_at, "created_on": job.created_on, "completed_at": job.completed_at,
        "is_active": job.status in GlobalPlanningJob.ACTIVE_STATUSES, "error_summary": job.error_summary,
    }
