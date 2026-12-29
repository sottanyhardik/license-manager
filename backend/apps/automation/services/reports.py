"""Roll up licence-pipeline results (P7): latest successful run per licence -> exception queue + CSV. Read-only."""
from __future__ import annotations

import csv
import io
from collections import Counter

from apps.automation.models import AutomationJob as J
from apps.automation.steps.licence import JOB_TYPE

SCAN_LIMIT = 2000  # newest successful runs scanned; older runs of a licence are superseded anyway


def _rows() -> list[dict]:
    from apps.license.models import LicenseDetailsModel

    latest: dict[int, J] = {}
    for job in J.objects.filter(job_type=JOB_TYPE, status=J.SUCCEEDED).order_by("-finished_at", "-id")[:SCAN_LIMIT]:
        lid = (job.payload or {}).get("license_id")
        if type(lid) is int and lid not in latest:
            latest[lid] = job
    numbers = dict(LicenseDetailsModel.objects.filter(pk__in=latest).values_list("pk", "license_number"))
    rows = []
    for lid, job in latest.items():
        done = (job.result or {}).get("completed", {})
        verify, rec = done.get("verify", {}), done.get("reconcile", {})
        rows.append({
            "license_id": lid, "license_number": numbers.get(lid, ""), "job_id": job.pk, "finished_at": job.finished_at,
            "unmapped": verify.get("unmapped", 0), "blank_description": verify.get("blank_description", 0),
            "needs_verification": bool(verify.get("needs_verification")),
            "discrepancies": rec.get("discrepancies", 0), "by_cause": rec.get("by_cause", {}),
        })
    return rows


def _is_exception(row: dict) -> bool:
    return row["needs_verification"] or row["discrepancies"] > 0


def pipeline_summary(limit: int = 20) -> dict:
    rows = _rows()
    causes: Counter = Counter()
    for row in rows:
        causes.update(dict.fromkeys(row["by_cause"], 1))  # licences per cause
    exceptions = sorted((r for r in rows if _is_exception(r)), key=lambda r: (-r["discrepancies"], -r["unmapped"], r["license_number"]))
    return {"licences_checked": len(rows), "needs_verification": sum(r["needs_verification"] for r in rows),
            "with_discrepancies": sum(r["discrepancies"] > 0 for r in rows), "by_cause": dict(causes), "exceptions": exceptions[:limit]}


def exceptions_csv() -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["license_number", "unmapped", "blank_description", "needs_verification", "discrepancies", "causes", "checked_at"])
    for r in pipeline_summary(limit=10**9)["exceptions"]:
        writer.writerow([r["license_number"], r["unmapped"], r["blank_description"], r["needs_verification"], r["discrepancies"],
                         "; ".join(f"{k}={v}" for k, v in r["by_cause"].items()), r["finished_at"].isoformat() if r["finished_at"] else ""])
    return out.getvalue()
