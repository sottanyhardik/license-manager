"""One flat, read-only import-item dataset per licence: the rows the Planning tab, the plan views and Allotment
all derive from. It only joins what the overview already computed (engine plan, saved plan, allotted/remaining
from the allotment ledger, mapping status); no quantity is calculated here.

Row identity: (sion, import item, target item, saved plan id). An engine line with no saved counterpart is a row
with plan_id None, planned 0. Eligible quantity sits on exactly one row per engine line, so sums never double count.
Not included: utilized (BOE) quantity; the Item Pivot owns that.
"""
from __future__ import annotations

from decimal import Decimal

from apps.license.services.sion.licence_plan_overview import build_overview, q2, q3

_SUM = (("eligible_quantity", "eligible_quantity"), ("planned_quantity", "planned_quantity"),
        ("allotted_quantity", "allotted_quantity"), ("remaining_quantity", "remaining_quantity"))


def _row(lic, sion, rules, exports, it, target, eng, saved):
    rule_id = (saved or eng or {}).get("rule_id")
    rule = rules.get(rule_id) or {}
    return {
        "license_id": lic["id"], "license_number": lic["license_number"], "sion": sion["norm"],
        "rule_id": rule_id, "rule_name": rule.get("name"), "rule_priority": rule.get("priority"),
        "rule_outcome": rule.get("outcome"),
        "export_items": exports,
        "import_item_id": it["id"], "import_item": it["description"], "import_hsn": it["hs_code"],
        "mapping_status": it["mapping"].get("status") if isinstance(it["mapping"], dict) else None,
        "target_item": target, "plan_id": saved["plan_id"] if saved else None,
        "eligible_quantity": eng["quantity"] if eng else q3(0), "eligible_cif": eng["cif"] if eng else q2(0),
        "planned_quantity": saved["quantity"] if saved else q3(0), "planned_cif": saved["cif"] if saved else q2(0),
        "allotted_quantity": saved["allotted_quantity"] if saved else q3(0),
        "remaining_quantity": saved["remaining_quantity"] if saved else q3(0),
        "plan_status": "PLANNED" if saved else "NOT_SAVED",
    }


def build_dataset(license_obj, overview: dict | None = None) -> dict:
    ov = overview or build_overview(license_obj)
    lic = {"id": ov["license"]["id"], "license_number": ov["license"]["license_number"]}
    rows: list[dict] = []
    for sion in ov["sions"]:
        rules = {r["rule_id"]: r for r in sion["rules"]}
        exports = [e["id"] for e in sion["export_items"]]
        for it in sion["import_items"]:
            engine = list(it["engine_plan"])
            for sv in it["saved_plan"]:
                # Pair with the engine line of the same target (and rule when known); each engine line once.
                i = next((k for k, e in enumerate(engine) if e["target_item"] == sv["target_item"]
                          and e.get("rule_id") == sv.get("rule_id")), None)
                if i is None:
                    i = next((k for k, e in enumerate(engine) if e["target_item"] == sv["target_item"]), None)
                eng = engine.pop(i) if i is not None else None
                rows.append(_row(lic, sion, rules, exports, it, sv["target_item"], eng, sv))
            rows += [_row(lic, sion, rules, exports, it, e["target_item"], e, None) for e in engine]
    totals = {k: q3(sum((Decimal(r[f]) for r in rows), Decimal("0"))) for k, f in _SUM}
    totals["planned_cif"] = q2(sum((Decimal(r["planned_cif"]) for r in rows), Decimal("0")))
    return {"license": lic, "warnings": ov["warnings"], "count": len(rows), "totals": totals, "rows": rows}
