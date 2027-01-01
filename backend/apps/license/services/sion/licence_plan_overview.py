"""Read-only licence plan overview: export items, SION, rules + outcome, import items with derived
mapping status, engine plan (plan_sion persist=False) beside the saved LicenseItemPlan rows.

No writes. Quantities come from the planner / stored columns; nothing is recomputed here except
the CIF of an engine line (qty x unit price, Decimal) for display.
"""
from __future__ import annotations

import logging
from decimal import Decimal, ROUND_HALF_UP

from apps.license.services.sion import rule_catalog
from apps.license.services.sion.mapping_review import classify_import_item

log = logging.getLogger(__name__)
Q3, Q2 = Decimal("0.001"), Decimal("0.01")


def q3(v) -> str:
    return str(Decimal(str(v or 0)).quantize(Q3, ROUND_HALF_UP))


def q2(v) -> str:
    return str(Decimal(str(v or 0)).quantize(Q2, ROUND_HALF_UP))


def _rule_outcomes(rules, trace):
    """MATCHED: rule had source rows and funded/claimed them. SHADOWED: matched but the waterfall
    was already exhausted by an earlier rule. NO_MATCH: nothing matched."""
    by_id = {t["rule_id"]: t for t in trace}
    out, last_matched = [], None
    for r in rules:
        t = by_id.get(r.id)
        if not t or t.get("skip_reason") == "NO_MATCH" or not t.get("matched_source_item_ids"):
            outcome, by = "NO_MATCH", None
        elif str(t.get("skip_reason") or "").startswith("WATERFALL"):
            outcome, by = "SHADOWED", last_matched
        else:
            outcome, by = "MATCHED", None
            last_matched = r.id
        out.append({"rule_id": r.id, "name": r.name, "priority": r.priority, "strategy": r.strategy,
                    "outcome": outcome, "shadowed_by": by})
    return out


def _engine(license_obj, sion):
    from apps.license.services.sion_planning_execution import PLAN_MODE_ALL, SionPlanningExecutionService

    res = SionPlanningExecutionService.plan_sion(
        sion, [license_obj.pk], persist=False, mode=PLAN_MODE_ALL)
    return next((r for r in res["results"] if r["license_id"] == license_obj.pk), None)


def build_overview(license_obj) -> dict:
    from apps.core.models import ItemNameModel
    from apps.license.models import LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan

    warnings: list[str] = []
    exports = list(LicenseExportItemModel.objects.filter(license=license_obj)
                   .select_related("norm_class").order_by("pk"))
    if not exports:
        warnings.append("NO_EXPORT_MANIFEST")
    sions = {}
    for e in exports:
        if e.norm_class_id:
            sions.setdefault(e.norm_class_id, e.norm_class)
    if len(sions) > 1:
        warnings.append("MULTI_SION")
    if exports and not sions:
        warnings.append("NO_SION_NORMS")

    imports = list(LicenseImportItemsModel.objects.filter(license=license_obj)
                   .select_related("hs_code").prefetch_related("items").order_by("serial_number", "pk"))
    plans = list(LicenseItemPlan.objects.filter(
        license=license_obj, is_active=True, is_deleted=False, is_cancelled=False,
    ).select_related("item_name", "planning_rule").order_by("planning_rule_priority", "pk"))

    out_sions = []
    for sion in sions.values():
        # A saved line belongs to the SION of the rule that generated it. Rule-less lines (manual or
        # legacy) cannot be attributed, so they are shown only when the licence has a single SION.
        saved_by_item: dict[int, list] = {}
        for p in plans:
            if (p.planning_rule.sion_id == sion.pk) if p.planning_rule_id else len(sions) == 1:
                saved_by_item.setdefault(p.import_item_id, []).append(p)
        rules = rule_catalog.list_rules(sion.norm_class, kinds=("planning",))
        engine, trace, engine_error = None, [], None
        try:
            engine = _engine(license_obj, sion)
        except Exception as exc:  # inactive licence/SION, planner config errors: still render the page
            engine_error = str(exc)
            log.info("plan overview engine unavailable for licence %s: %s", license_obj.pk, exc)
        lines = (engine or {}).get("lines", [])
        trace = (engine or {}).get("waterfall_trace", [])
        names = dict(ItemNameModel.objects.filter(
            pk__in={ln.get("item_name_id") for ln in lines if ln.get("item_name_id")}).values_list("pk", "name"))
        eng_by_item: dict[int, list] = {}
        for ln in lines:
            qty, price = Decimal(str(ln["requested_quantity"])), Decimal(str(ln["unit_price"] or 0))
            eng_by_item.setdefault(ln["import_item_id"], []).append({
                "target_item": names.get(ln.get("item_name_id"), ""), "quantity": q3(qty),
                "cif": q2(qty * price), "rule_id": ln.get("planning_rule_id")})
        from apps.license.services.sion.plan_views import status_with_unlinked
        line_status = status_with_unlinked([p for v in saved_by_item.values() for p in v])
        items_out = []
        for it in imports:
            saved = [{"plan_id": p.pk, "target_item": p.item_name.name if p.item_name_id else "",
                      "quantity": q3(p.planned_quantity), "cif": q2(p.planned_cif_fc), "stage": "PLANNED",
                      "rule_id": p.planning_rule_id,
                      "allotted_quantity": q3(line_status[p.pk]["used_quantity"]),
                      "remaining_quantity": q3(line_status[p.pk]["remaining_quantity"])}
                     for p in saved_by_item.get(it.pk, [])]
            items_out.append({
                "id": it.pk, "hs_code": it.hs_code.hs_code if it.hs_code_id else "",
                "description": it.description or "", "quantity": q3(it.quantity),
                "available_quantity": q3(it.available_quantity),
                "mapping": classify_import_item(it, sion_known=True),
                "engine_plan": eng_by_item.get(it.pk, []), "saved_plan": saved})

        def sig(rows, qk):
            return sorted((r["target_item"], r[qk], r["cif"]) for r in rows)
        eng_rows = [r for v in eng_by_item.values() for r in v]
        saved_rows = [r for it in items_out for r in it["saved_plan"]]
        if not saved_rows:
            cmp = "NOT_SAVED"
        else:
            cmp = "SAME" if sig(eng_rows, "quantity") == sig(saved_rows, "quantity") else "DIFFERENT"
        out_sions.append({
            "norm": sion.norm_class,
            "export_items": [{"id": e.pk, "description": e.description or "", "cif_fc": q2(e.cif_fc)}
                             for e in exports if e.norm_class_id == sion.pk],
            "rules": _rule_outcomes(rules, trace), "import_items": items_out,
            "engine_vs_saved": cmp, "engine_error": engine_error})
    return {"license": {"id": license_obj.pk, "license_number": license_obj.license_number},
            "sions": out_sions, "warnings": warnings}
