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


def _unlinked_shares(plans, untargeted_only=False) -> dict:
    """Allotments the plan-cap status does not count (anything but a PLAN debit that names its target), attributed
    like the Item Pivot does: by the parent allotment's target. Target with a plan line in the source group -> that
    line(s); target without a plan line -> not attributed (owner D2); no target -> every line of the group
    (owner D1: proportional by planned CIF). The last line takes the rounding residue so parts sum exactly.
    ``untargeted_only`` keeps just the no-target part (the Item Pivot already counts targeted usage itself)."""
    from django.db.models import Q, Sum

    from apps.allotment.models import AllotmentItems
    from apps.license.models import LicenseImportItemsModel
    from apps.license.services.plan_enforcement import _ALLOTTED_FILTER
    from apps.license.services.plan_grouping import plan_group_key

    if not plans:
        return {}
    from apps.license.models import LicenseItemPlan

    counted = Q(allocation_basis="PLAN", planning_target_item__isnull=False)
    lic_ids = {p.license_id for p in plans}
    # One cheap probe: most licences have no such allotment, so skip the plan/source loading entirely.
    if not AllotmentItems.objects.filter(_ALLOTTED_FILTER, item__license_id__in=lic_ids).exclude(counted).exists():
        return {}
    plans = list(LicenseItemPlan.objects.filter(
        license_id__in={p.license_id for p in plans}, is_active=True, is_deleted=False, is_cancelled=False,
    ).select_related("import_item"))
    sources = LicenseImportItemsModel.objects.filter(license_id__in={p.license_id for p in plans}) \
        .select_related("hs_code").prefetch_related("items")
    gkey = {s.id: (s.license_id, plan_group_key(s)) for s in sources}
    used: dict = {}  # (group, target or None) -> [qty, cif]
    for r in AllotmentItems.objects.filter(_ALLOTTED_FILTER, item_id__in=gkey).exclude(counted) \
            .values("item_id", "allotment__planning_target_item_id").annotate(q=Sum("qty"), c=Sum("cif_fc")):
        u = used.setdefault((gkey[r["item_id"]], r["allotment__planning_target_item_id"]), [Decimal("0"), Decimal("0")])
        u[0] += r["q"] or 0
        u[1] += r["c"] or 0
    by_group: dict = {}
    for p in plans:
        if p.import_item_id in gkey:
            by_group.setdefault(gkey[p.import_item_id], []).append(p)
    out: dict = {}

    def add(pk, q, c):
        o = out.get(pk, (Decimal("0"), Decimal("0")))
        out[pk] = (o[0] + q, o[1] + c)

    for (g, target), (uq, uc) in used.items():
        if untargeted_only and target is not None:
            continue
        ps = [p for p in by_group.get(g, []) if target is None or p.item_name_id == target]
        if not ps:
            continue  # D2: names a target that has no plan line here
        weight = sum((p.planned_cif_fc for p in ps), Decimal("0"))
        left_q, left_c = uq, uc
        for i, p in enumerate(ps):
            w = (p.planned_cif_fc / weight) if weight else Decimal(1) / len(ps)
            last = i == len(ps) - 1
            q = left_q if last else (uq * w).quantize(Decimal("0.001"))
            c = left_c if last else (uc * w).quantize(Decimal("0.01"))
            add(p.pk, q, c)
            left_q, left_c = left_q - q, left_c - c
    return out


def status_with_unlinked(plans) -> dict:
    """plan_line_status_for_many plus each line's share of untargeted allotments (display only; the cap is unchanged)."""
    from apps.license.services.plan_enforcement import plan_line_status_for_many

    status = plan_line_status_for_many(plans)
    for pk, (q, c) in _unlinked_shares(plans).items():
        if pk not in status:
            continue
        st = status[pk]
        st["used_quantity"] += q
        st["used_cif_fc"] += c
        st["remaining_quantity"] = max(Decimal("0"), st["original_quantity"] - st["used_quantity"])
        st["remaining_cif_fc"] = max(Decimal("0"), st["original_cif_fc"] - st["used_cif_fc"])
    return status


def status_with_unlinked_for(plan_line) -> dict:
    """Single-line form of status_with_unlinked (Allotment's cap and the candidate lists use this)."""
    return status_with_unlinked([plan_line])[plan_line.pk]


def _add(bucket, p, st):
    bucket["lines"] += 1
    bucket["quantity"] += p.planned_quantity
    bucket["cif"] += p.planned_cif_fc
    # Allotted/remaining come from the allotment ledger (plan_line_status_for_many), never stored columns.
    bucket["aq"] += st["used_quantity"]
    bucket["rq"] += st["remaining_quantity"]
    bucket["ac"] += st["used_cif_fc"]
    bucket["rc"] += st["remaining_cif_fc"]


def _fmt(key_fields, b):
    return {**key_fields, "lines": b["lines"], "planned_quantity": q3(b["quantity"]), "planned_cif_fc": q2(b["cif"]),
            "allotted_quantity": q3(b["aq"]), "remaining_quantity": q3(b["rq"]),
            "allotted_cif_fc": q2(b["ac"]), "remaining_cif_fc": q2(b["rc"])}


def _zero():
    return {k: Decimal("0") for k in ("quantity", "cif", "aq", "rq", "ac", "rc")} | {"lines": 0}


def plan_views(group_by=None, filters=None) -> dict:
    from apps.license.models import LicenseExportItemModel

    f = filters or {}
    plans = list(_plans(f))
    status = status_with_unlinked(plans)
    total = _zero()
    groups: dict = {}
    for p in plans:
        _add(total, p, status[p.pk])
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
        _add(b[1], p, status[p.pk])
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
