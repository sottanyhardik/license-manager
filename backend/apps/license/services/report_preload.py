"""Batch the per-licence aggregates a report would otherwise query once per licence (DEF-004).

Every figure is computed by the same grouping and sums as the per-licence model code, with
``license_id`` added to the GROUP BY, so batched and unbatched results are identical
(``apps/license/tests/test_report_preload.py`` proves it). The results are stored on the
instances and read by ``LicenseDetailsModel``; like ``_preloaded_balance_cif`` they are
request-scoped and read-only, so never preload an instance you then mutate.
"""
from collections import defaultdict
from decimal import Decimal

from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce

from apps.core.constants import DEC_0, DEC_000
from apps.core.utils.decimal_utils import to_decimal
from apps.license.models import LicenseImportItemsModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator


def _qty_sums():
    return {
        "available_quantity_sum": Coalesce(Sum("available_quantity"), Value(DEC_000), output_field=DecimalField()),
        "quantity_sum": Coalesce(Sum("quantity"), Value(DEC_000), output_field=DecimalField()),
    }


def _grouped_rows(ids, fields):
    """Rows shaped like ``import_license.values(*fields).annotate(qty sums).order_by('items__name')``, per licence."""
    rows = (
        LicenseImportItemsModel.objects.filter(license_id__in=ids)
        .values("license_id", *fields)
        .annotate(**_qty_sums())
        # description/hs_code break ties so both paths pick the same row per item name (NEW-001)
        .order_by("license_id", "items__name", "description", "hs_code__hs_code")
    )
    by_license = defaultdict(list)
    for row in rows:
        by_license[row.pop("license_id")].append(row)
    return by_license


def preload_report_aggregates(licenses):
    """Preload credit, the two grouped import summaries and the restriction-group sums for ``licenses``."""
    licenses = list(licenses)
    ids = [lic.id for lic in licenses]
    if not ids:
        return

    credit = LicenseBalanceCalculator.calculate_credit_for_licenses(ids)
    by_name = _grouped_rows(ids, ["hs_code__hs_code", "items__name", "description"])
    by_group = _grouped_rows(ids, ["items__group__name", "description", "hs_code__hs_code", "items__name"])

    sums = defaultdict(dict)
    for row in (
        LicenseImportItemsModel.objects.filter(license_id__in=ids)
        .values("license_id", "items__group__name")
        .annotate(
            dv=Coalesce(Sum("debited_value"), Value(DEC_0), output_field=DecimalField()),
            av=Coalesce(Sum("allotted_value"), Value(DEC_0), output_field=DecimalField()),
        )
    ):
        sums[row["license_id"]][row["items__group__name"]] = (
            to_decimal(row["dv"] or DEC_0, DEC_0) + to_decimal(row["av"] or DEC_0, DEC_0)
        )

    for lic in licenses:
        lic._preloaded_credit = credit.get(lic.id, DEC_0)
        lic._preloaded_group_sums = sums.get(lic.id, {})
        # cached_property stores in the instance __dict__; seeding it replaces the per-licence query.
        lic.__dict__["import_license_grouped"] = by_name.get(lic.id, [])
        lic.__dict__["import_license_group_grouped"] = by_group.get(lic.id, [])
