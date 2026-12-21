"""Read-only dry run: how much of the Licence Import Item mapping is already confirmed and reusable.

The "runtime dictionary" is the existing ``ImportItemMappingApproval`` registry (no new table, no schema change), so
there is nothing to insert or update; this reports what future imports would reuse automatically. Writes nothing.
"""
import json
from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.license.models import ImportItemDescriptionMapping, ImportItemMappingApproval, LicenseImportItemsModel
from apps.license.services.product_intelligence import import_item_approval as ia
from apps.license.services.product_intelligence.mapping_workspace import pending_occurrences


class Command(BaseCommand):
    help = "Read-only report of confirmed Import Item mappings reusable by future migrations."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", dest="json_output")

    def handle(self, *args, **options):
        if settings.IS_PRODUCTION:
            raise CommandError("Development-only report: refused in production.")
        records = list(LicenseImportItemsModel.objects.select_related("hs_code").prefetch_related("items"))
        covered = ia.coverage(records)
        keys = defaultdict(set)  # (description_key, hsn) -> {item-id tuples} of linked records
        for r in records:
            combo = ia.combination(r)
            if combo:
                keys[(combo[0], combo[2])].add(tuple(sorted(i.pk for i in r.items.all())))
        approvals = list(ImportItemMappingApproval.objects.filter(is_active=True).select_related("item"))
        by_key = defaultdict(list)
        for a in approvals:
            by_key[(a.description_key, a.hsn_code)].append(a)
        confirmed = [a for a in approvals if a.status == ImportItemMappingApproval.USER_APPROVED]
        report = {
            "database": connection.settings_dict.get("HOST") or "local socket",
            "total_import_items": len(records),
            "records_covered_by_confirmed_approval": len(covered),
            "pending_records": sum(pending_occurrences().values()),
            "unique_description_hsn_keys": len(keys),
            "active_approvals": len(approvals),
            "confirmed_approvals": len(confirmed),
            "cleared_approvals": len(approvals) - len(confirmed),
            "duplicate_keys": sum(len(v) > 1 for v in by_key.values()),
            "conflicting_keys": sum(len({a.item_id for a in v}) > 1 for v in by_key.values()),
            "records_flagged_conflict": ImportItemDescriptionMapping.objects.filter(
                status=ImportItemDescriptionMapping.CONFLICT).count(),
            "invalid_canonical_refs": sum(1 for a in confirmed if not a.item_id),
            "expected_dictionary_insertions": 0,
            "expected_dictionary_updates": 0,
            "note": "Existing approvals are the dictionary; no table is created or written.",
        }
        if options["json_output"]:
            self.stdout.write(json.dumps(report, indent=2))
        else:
            for k, v in report.items():
                self.stdout.write(f"{k}: {v}")
