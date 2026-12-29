"""The licence pipeline: snapshot -> map_by_rules (opt-in) -> request_replan (opt-in) -> verify -> reconcile.

Read-only unless the run's payload asks for a change (``apply_rule_mapping`` / ``request_replan``), so enqueuing a run can
never write mapping data by surprise. Domain services are imported lazily and called through their existing public functions.
"""
from __future__ import annotations

from django.db import transaction

from apps.automation.pipeline import Step, StepFailed, StepOutcome, register_pipeline

JOB_TYPE = "licence_pipeline"


def _license_id(job) -> int:
    value = (job.payload or {}).get("license_id")
    if type(value) is not int:
        raise StepFailed("payload.license_id (int) is required", retryable=False)
    return value


def _counts(license_id: int) -> dict:
    from django.db.models import Q

    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel

    if not LicenseDetailsModel.objects.filter(pk=license_id).exists():
        raise StepFailed(f"licence {license_id} does not exist", retryable=False)
    lines = LicenseImportItemsModel.objects.filter(license_id=license_id)
    return {
        "import_lines": lines.count(),
        "unmapped": lines.filter(items__isnull=True).count(),
        "blank_description": lines.filter(Q(description__isnull=True) | Q(description__regex=r"^\s*$")).count(),
    }


def snapshot(job) -> StepOutcome:
    return StepOutcome.done(_counts(_license_id(job)))


def map_by_rules(job) -> StepOutcome:
    if not (job.payload or {}).get("apply_rule_mapping"):
        return StepOutcome.skip("not requested")
    from apps.license.services.product_intelligence.rule_auto_mapping import map_licence_by_rules

    return StepOutcome.done(dict(map_licence_by_rules(_license_id(job), None)))


def request_replan(job) -> StepOutcome:
    if not (job.payload or {}).get("request_replan"):
        return StepOutcome.skip("not requested")
    from apps.license.services.replan_requests import request_license_replan

    req = request_license_replan(license_id=_license_id(job), reason="automation_pipeline", source_model="automation.AutomationJob", source_pk=job.pk)
    return StepOutcome.done({"requested": True, "request_id": req.pk if isinstance(getattr(req, "pk", None), int) else None})


def verify(job) -> StepOutcome:
    counts = _counts(_license_id(job))
    return StepOutcome.done({"unmapped": counts["unmapped"], "blank_description": counts["blank_description"], "needs_verification": counts["unmapped"] > 0})


def reconcile(job) -> StepOutcome:
    from apps.license.services.cross_surface_reconciliation import collect_surfaces

    with transaction.atomic():  # same as the audit command: read the surfaces, never keep anything
        res = collect_surfaces([_license_id(job)], include_pivot=False, include_item_report=False)
        transaction.set_rollback(True)
    return StepOutcome.done({"licences_checked": res.licences_checked, "import_items_checked": res.import_items_checked,
                             "discrepancies": len(res.discrepancies), "by_cause": {k: v["count"] for k, v in res.by_cause().items()}})


def register() -> None:
    register_pipeline(JOB_TYPE, [Step("snapshot", snapshot), Step("map_by_rules", map_by_rules), Step("request_replan", request_replan),
                                 Step("verify", verify), Step("reconcile", reconcile)])
