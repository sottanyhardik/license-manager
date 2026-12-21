"""Read-only simulation of the E132 Group 1 shared pool (owner approval for Rule 80).

Runs inside a transaction that is ALWAYS rolled back: applies the core.0023 memberships, recomputes the
actual usage of every E132 licence with and without group-pool resolution and reports quantity / CIF FC /
classification differences. Nothing is written; historical plans, BOE quantities and CIF FC are not touched.
"""
import csv
import importlib

from django.apps import apps as django_apps
from django.core.management.base import BaseCommand
from django.db import transaction


def _snapshot(license_ids, resolve_groups):
    from apps.license.services.planning_usage_reconciliation import aggregate_license_usage

    out = {}
    for lid in license_ids:
        usage = aggregate_license_usage(lid, resolve_groups=resolve_groups)
        for (source, target), bucket in usage["legacy_mapped"].items():
            out[(lid, source, target)] = (bucket["boe_used_quantity"], bucket["boe_used_cif"])
        out[(lid, "UNMAPPED")] = (len(usage["unmapped_usage"]), sum(u["cif_fc"] for u in usage["unmapped_usage"]))
    return out


class Command(BaseCommand):
    help = "Simulate E132 Group 1 pool resolution (always rolled back). Optional --report CSV."

    def add_arguments(self, parser):
        parser.add_argument("--report")

    def handle(self, *args, **options):
        from apps.core.models import ItemNameModel
        from apps.license.models import LicenseExportItemModel
        from apps.license.services.planning_actual_target_mapping import resolve_targets_for_source

        names = dict(ItemNameModel.objects.values_list("pk", "name"))
        ids = sorted(set(LicenseExportItemModel.objects.filter(norm_class__norm_class="E132").values_list("license_id", flat=True)))
        rows = []
        with transaction.atomic():
            importlib.import_module("apps.core.migrations.0023_e132_group1_item_memberships").forwards(django_apps, None)
            before, after = _snapshot(ids, False), _snapshot(ids, True)
            transaction.set_rollback(True)
        for key in sorted(set(before) | set(after), key=str):
            if before.get(key) != after.get(key):
                label = names.get(key[2], key[2]) if len(key) == 3 else "UNMAPPED (count, CIF FC)"
                rows.append({"license_id": key[0], "bucket": label, "source_item": key[1] if len(key) == 3 else "",
                             "before": before.get(key), "after": after.get(key)})
        self.stdout.write(f"E132 licences simulated: {len(ids)}; changed buckets: {len(rows)}; "
                          f"licences affected: {len({r['license_id'] for r in rows})}")
        for row in rows[:40]:
            self.stdout.write(f"  lic {row['license_id']} {row['bucket']}: {row['before']} -> {row['after']}")
        multi = 0
        from apps.license.models import LicenseImportItemsModel
        cache = {}
        for source in LicenseImportItemsModel.objects.filter(license_id__in=ids).select_related("hs_code").prefetch_related("items"):
            if len(resolve_targets_for_source(source, cache).target_ids) > 1:
                multi += 1
        self.stdout.write(f"classification: rule expressions unchanged; import items resolving to >1 target (existing split rows): {multi}")
        if options["report"] and rows:
            with open(options["report"], "w", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
