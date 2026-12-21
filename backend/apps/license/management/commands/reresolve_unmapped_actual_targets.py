"""Re-resolve BOE / allotment parents stuck in UNMAPPED_* using current rules.

Data-only. DEFAULT IS DRY-RUN (no writes). ``--apply`` persists, and only for
parents whose every source row resolves to exactly one, identical, configured
target. Split (several candidates), no-candidate and mixed parents are reported
as exceptions and never touched. Already-mapped parents (MAPPED_*,
INVALID_PERSISTED_TARGET) are never selected, so re-running is idempotent.
Uses the existing planning_target_item / planning_mapping_status /
planning_mapping_source fields and ``resolve_targets_for_source``.
"""
import csv
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

ELIGIBLE_STATUSES = ("UNMAPPED_AMBIGUOUS", "UNMAPPED_NO_TARGET")


def resolve_parent(rows, cache):
    """Return (target_id|None, reason) for a parent's source rows."""
    from apps.license.services.planning_actual_target_mapping import resolve_targets_for_source

    sources = {}
    for row in rows:
        source = getattr(row, "sr_number", None) or getattr(row, "item", None)
        if source is not None:
            sources[source.pk] = source
    if not sources:
        return None, "NO_SOURCE_ROWS", ()
    targets = set()
    for source in sources.values():
        resolution = resolve_targets_for_source(source, cache)
        if not resolution.target_ids:
            return None, "NO_CANDIDATE", ()
        if not resolution.is_unique:
            return None, "SPLIT_MULTIPLE_CANDIDATES", resolution.target_ids
        targets.add(resolution.target_ids[0])
    if len(targets) != 1:
        return None, "MIXED_TARGETS", tuple(sorted(targets))
    target = targets.pop()
    return target, "RESOLVED_UNIQUE", (target,)


class Command(BaseCommand):
    help = "Dry-run (default) or apply deterministic re-resolution of UNMAPPED_* BOE/allotment parents."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Persist unique resolutions (default: dry-run).")
        parser.add_argument("--license-number", action="append", default=[], help="Limit to licence number(s); repeatable.")
        parser.add_argument("--report", help="Write a before/after CSV to this path.")

    def _parents(self, label):
        from apps.allotment.models import AllotmentModel
        from apps.bill_of_entry.models import BillOfEntryModel

        if label == "BOE":
            return BillOfEntryModel.objects.prefetch_related("item_details__sr_number__items")
        return AllotmentModel.objects.prefetch_related("allotment_details__item__items")

    def handle(self, *args, **options):
        apply, numbers = options["apply"], options["license_number"]
        counts, report = Counter(), []
        cache = {}
        with transaction.atomic():
            for label in ("BOE", "ALLOTMENT"):
                qs = self._parents(label).filter(
                    planning_mapping_status__in=ELIGIBLE_STATUSES, planning_target_item__isnull=True,
                )
                if apply:
                    qs = qs.select_for_update(of=("self",))
                for parent in qs.order_by("pk"):
                    rows = list(parent.item_details.all() if label == "BOE" else parent.allotment_details.all())
                    licences = sorted({
                        (getattr(r, "sr_number", None) or getattr(r, "item", None)).license.license_number
                        for r in rows if (getattr(r, "sr_number", None) or getattr(r, "item", None))
                    })
                    if numbers and not set(numbers) & set(licences):
                        continue
                    target_id, reason, candidates = resolve_parent(rows, cache)
                    before = parent.planning_mapping_status
                    after = "MAPPED_DETERMINISTIC" if target_id else before
                    counts[reason] += 1
                    wrote = False
                    if apply and target_id:
                        parent.planning_target_item_id = target_id
                        parent.planning_mapping_status = "MAPPED_DETERMINISTIC"
                        parent.planning_mapping_source = "UNIQUE_TARGET"
                        parent.save(update_fields=["planning_target_item", "planning_mapping_status", "planning_mapping_source"])
                        wrote = True
                    report.append({
                        "parent_type": label, "parent_id": parent.pk, "licences": "|".join(licences),
                        "rows": len(rows), "status_before": before, "status_after": after,
                        "target_before": "", "target_after": target_id or "",
                        "candidates": "|".join(map(str, candidates)), "outcome": reason,
                        "exception": "" if target_id else "YES", "written": wrote,
                    })
            if not apply:
                transaction.set_rollback(True)
        mode = "APPLY" if apply else "DRY-RUN (no writes)"
        self.stdout.write(f"[{mode}] parents examined: {len(report)}")
        for key, value in sorted(counts.items()):
            self.stdout.write(f"  {key}: {value}")
        if options["report"] and report:
            with open(options["report"], "w", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(report[0]))
                writer.writeheader()
                writer.writerows(report)
            self.stdout.write(f"report: {options['report']}")
