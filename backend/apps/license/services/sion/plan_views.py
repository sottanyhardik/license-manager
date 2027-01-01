"""Read-only grouped views over stored LicenseItemPlan rows (Decimal sums of persisted columns)."""
from __future__ import annotations

from decimal import Decimal

from apps.license.services.sion.licence_plan_overview import q2, q3

GROUPS = ("licence", "export_item", "import_item", "rule")


def _plans(f):
    from apps.license.models import LicenseItemPlan

    qs = LicenseItemPlan.objects.filter(is_active=True, is_deleted=False, is_cancelled=False).select_related(
        "license", "item_name", "import_item__hs_code", "planning_rule__sion")
    if f.get("license_number"):
        qs = qs.filter(license__license_number=f["license_number"])
    if f.get("rule_id") is not None:
        qs = qs.filter(planning_rule_id=f["rule_id"])
    if f.get("item_name"):
        qs = qs.filter(item_name__name__icontains=f["item_name"])
    if f.get("hs_code"):
        qs = qs.filter(import_item__hs_code__hs_code__startswith=f["hs_code"])
    if f.get("norm"):
        qs = qs.filter(planning_rule__sion__norm_class=f["norm"])
    return qs.order_by("license_id", "pk")


def _add(bucket, p):
    bucket["lines"] += 1
    bucket["quantity"] += p.planned_quantity
    bucket["cif"] += p.planned_cif_fc


def _fmt(key_fields, b):
    return {**key_fields, "lines": b["lines"], "planned_quantity": q3(b["quantity"]), "planned_cif_fc": q2(b["cif"])}


def _zero():
    return {"lines": 0, "quantity": Decimal("0"), "cif": Decimal("0")}


def plan_views(group_by=None, filters=None) -> dict:
    from apps.license.models import LicenseExportItemModel

    f = filters or {}
    plans = list(_plans(f))
    total = _zero()
    groups: dict = {}
    for p in plans:
        _add(total, p)
        if group_by == "licence":
            key, kf = p.license_id, {"license_id": p.license_id, "license_number": p.license.license_number}
        elif group_by == "import_item":
            key = p.import_item_id
            kf = {"import_item_id": key, "description": p.import_item.description or "",
                  "hs_code": p.import_item.hs_code.hs_code if p.import_item.hs_code_id else ""}
        elif group_by == "rule":
            r = p.planning_rule
            key = p.planning_rule_id
            kf = {"rule_id": key, "name": r.name if r else None, "norm": r.sion.norm_class if r else None}
        elif group_by == "export_item":
            norm_id = p.planning_rule.sion_id if p.planning_rule_id else None
            key, kf = (p.license_id, norm_id), {"license_id": p.license_id, "sion_id": norm_id}
        else:
            continue
        b = groups.setdefault(key, (kf, _zero()))
        _add(b[1], p)
    if group_by == "export_item":
        # One query for every group's export items (was two per group), bucketed by (licence, SION).
        wanted = {k for k in groups if k[1]}
        by_key: dict = {}
        if wanted:
            for e in LicenseExportItemModel.objects.filter(
                    license_id__in={k[0] for k in wanted}, norm_class_id__in={k[1] for k in wanted}).order_by("pk"):
                by_key.setdefault((e.license_id, e.norm_class_id), []).append(e)
        rows = []
        for key, (kf, b) in groups.items():
            exports = by_key.get(key, [])
            pool = sum((e.cif_fc for e in exports), Decimal("0"))
            rows.append({**_fmt(kf, b), "sion_cif_pool": q2(pool),
                         "export_items": [{"id": e.pk, "description": e.description or "", "cif_fc": q2(e.cif_fc)}
                                          for e in exports]})
    else:
        rows = [_fmt(kf, b) for kf, b in groups.values()]
    return {"group_by": group_by, "stage": "PLANNED", "summary": _fmt({}, total), "results": rows}
