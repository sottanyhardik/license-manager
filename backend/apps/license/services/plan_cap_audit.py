"""Read-only group-level cap audit: active plans must not exceed their entitlement.

Quantity cap = Σ quantity of the plan group (licence + HSN + description, `plan_group_key`); plans are anchored on one
member, so the line's own quantity is not the cap. CIF cap = Σ export-item CIF of the licence. Nothing is written.
"""
from collections import defaultdict
from decimal import Decimal

from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan
from apps.license.services.plan_grouping import plan_group_key

QTY_TOL, CIF_TOL = Decimal("0.01"), Decimal("0.01")


def cap_violations(license_ids=None) -> list[dict]:
    plans = LicenseItemPlan.objects.filter(is_active=True, is_deleted=False, is_cancelled=False)
    if license_ids is not None:
        plans = plans.filter(license_id__in=license_ids)
    lids = set(plans.values_list("license_id", flat=True))
    group_of, cap = {}, defaultdict(Decimal)
    items = LicenseImportItemsModel.objects.filter(license_id__in=lids).select_related("hs_code").prefetch_related("items")
    for item in items.iterator(chunk_size=2000):
        key = (item.license_id, plan_group_key(item))
        group_of[item.pk] = key
        cap[key] += item.quantity or Decimal("0")
    planned_qty, planned_cif, licence_cif = defaultdict(Decimal), defaultdict(Decimal), defaultdict(Decimal)
    for plan in plans.values("import_item_id", "license_id", "planned_quantity", "planned_cif_fc"):
        planned_qty[group_of.get(plan["import_item_id"])] += plan["planned_quantity"] or Decimal("0")
        planned_cif[plan["license_id"]] += plan["planned_cif_fc"] or Decimal("0")
    for lid, cif in LicenseExportItemModel.objects.filter(license_id__in=lids).values_list("license_id", "cif_fc"):
        licence_cif[lid] += cif or Decimal("0")
    out = [{"kind": "QTY", "license_id": key[0] if key else None, "group": key[1] if key else "ORPHAN", "planned": q, "cap": cap.get(key, Decimal("0"))}
           for key, q in planned_qty.items() if q > cap.get(key, Decimal("0")) + QTY_TOL]
    out += [{"kind": "CIF", "license_id": lid, "group": "", "planned": c, "cap": licence_cif[lid]}
            for lid, c in planned_cif.items() if c > licence_cif[lid] + CIF_TOL]
    return out
