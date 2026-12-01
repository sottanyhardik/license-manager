"""Read-only RC12 data-review list (owner 2026-11-20): licences whose import and export CIF FC totals differ.

    python manage.py export_rc12_review [path]     # default /tmp/rc12_review_<date>.csv

Never writes to the database. No automatic data change is made.
"""
import csv
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db.models import DecimalField, Subquery, OuterRef, Sum, Value
from django.db.models.functions import Coalesce

ZERO = Decimal("0")


class Command(BaseCommand):
    help = "Write a CSV of licences where sum(import cif_fc) != sum(export cif_fc) (read-only)"

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", default="")

    def handle(self, *args, **opts):
        from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel

        def _sum(model):
            return Coalesce(
                Subquery(
                    model.objects.filter(license=OuterRef("pk")).order_by().values("license")
                    .annotate(t=Sum("cif_fc")).values("t")[:1],
                    output_field=DecimalField(max_digits=20, decimal_places=2),
                ),
                Value(ZERO), output_field=DecimalField(max_digits=20, decimal_places=2),
            )

        qs = (
            LicenseDetailsModel.objects.select_related("exporter")
            .annotate(import_total=_sum(LicenseImportItemsModel), export_total=_sum(LicenseExportItemModel))
            .order_by("license_number")
        )
        path = opts["path"] or f"/tmp/rc12_review_{date.today().isoformat()}.csv"
        count = 0
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["license_number", "sion", "company", "import_cif_fc_sum", "export_cif_fc_sum", "difference"])
            for lic in qs.iterator():
                imp, exp = Decimal(lic.import_total or 0), Decimal(lic.export_total or 0)
                if imp == exp:
                    continue
                w.writerow([lic.license_number, lic.get_norm_class,
                            lic.exporter.name if lic.exporter_id else (lic.archived_exporter_name or ""),
                            f"{imp:.2f}", f"{exp:.2f}", f"{imp - exp:.2f}"])
                count += 1
        self.stdout.write(f"rc12 review rows: {count}  written: {path}")
