"""Map unmapped BOEs to the active item name equal to their product name.

DEFAULT IS DRY-RUN. ``--apply`` writes. Only BOEs with no target and an UNMAPPED_* status are touched;
user-selected and already-mapped BOEs are never selected, so re-running is idempotent.
"""
import csv
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

ELIGIBLE_STATUSES = ("UNMAPPED_AMBIGUOUS", "UNMAPPED_NO_TARGET")


class Command(BaseCommand):
    help = "Dry-run (default) or apply product_name -> planning target item for unmapped BOEs."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--report", help="Write a before/after CSV to this path.")

    def handle(self, *args, **options):
        from apps.bill_of_entry.models import BillOfEntryModel
        from apps.core.models import ItemNameModel

        apply = options["apply"]
        names = {n.lower(): pk for pk, n in ItemNameModel.objects.filter(is_active=True).values_list("pk", "name")}
        counts, report = Counter(), []
        with transaction.atomic():
            qs = BillOfEntryModel.objects.filter(
                planning_mapping_status__in=ELIGIBLE_STATUSES, planning_target_item__isnull=True,
            ).order_by("pk")
            for boe in qs.iterator(chunk_size=500):
                key = (boe.product_name or "").strip().lower()
                target = names.get(key) if key else None
                outcome = "NO_PRODUCT_NAME" if not key else ("MAPPED" if target else "NO_MATCHING_ACTIVE_ITEM")
                counts[outcome] += 1
                if target and apply:
                    BillOfEntryModel.objects.filter(pk=boe.pk, planning_target_item__isnull=True).update(
                        planning_target_item_id=target, planning_mapping_status="MAPPED_DETERMINISTIC",
                        planning_mapping_source="PRODUCT_NAME",
                    )
                report.append({"boe_id": boe.pk, "product_name": boe.product_name, "status_before": boe.planning_mapping_status,
                               "target_after": target or "", "outcome": outcome, "written": bool(target and apply)})
            if not apply:
                transaction.set_rollback(True)
        self.stdout.write(f"[{'APPLY' if apply else 'DRY-RUN (no writes)'}] examined: {sum(counts.values())}")
        for key, value in sorted(counts.items()):
            self.stdout.write(f"  {key}: {value}")
        if options["report"] and report:
            with open(options["report"], "w", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(report[0]))
                writer.writeheader()
                writer.writerows(report)
            self.stdout.write(f"report: {options['report']}")
