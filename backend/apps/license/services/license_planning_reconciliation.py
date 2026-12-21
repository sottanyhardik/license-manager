"""Read-only licence-level planning reconciliation.

Single backend source for the Planning module's KPI/exception panel. It reuses
``LicenseBalanceCalculator`` (licence totals), ``aggregate_license_usage``
(BOE / open-allotment usage and unmapped exceptions) and persisted
``LicenseItemPlan`` rows. It never writes and never recalculates plans.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from apps.license.models import LicenseDetailsModel, LicenseItemPlan
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.services.planning_usage_reconciliation import aggregate_license_usage

ZERO = Decimal("0")
CIF_Q = Decimal("0.01")
QTY_Q = Decimal("0.001")


def _d(value) -> Decimal:
    return Decimal(str(value)) if value is not None else ZERO


def _cif(value) -> Decimal:
    return _d(value).quantize(CIF_Q)


def _qty(value) -> Decimal:
    return _d(value).quantize(QTY_Q)


def reconcile_license_planning(license_id: int) -> dict:
    license_obj = LicenseDetailsModel.objects.get(pk=license_id)
    usage = aggregate_license_usage(license_id)

    boe_cif = sum((b["boe_used_cif"] for b in usage["mapped"].values()), ZERO) + sum(
        (b["boe_used_cif"] for b in usage["unmapped_by_source"].values()), ZERO)
    allot_cif = sum((b["unlinked_allotment_cif"] for b in usage["mapped"].values()), ZERO) + sum(
        (b["unlinked_allotment_cif"] for b in usage["unmapped_by_source"].values()), ZERO)
    actual_used = boe_cif + allot_cif

    total_cif = _d(LicenseBalanceCalculator.calculate_credit(license_obj))
    actual_balance = total_cif - actual_used

    plans = list(
        LicenseItemPlan.objects.filter(license_id=license_id)
        .select_related("item_name", "import_item", "planning_rule")
        .order_by("import_item__serial_number", "pk")
    )
    usage_by_target = defaultdict(lambda: {"boe_cif": ZERO, "boe_qty": ZERO, "allot_cif": ZERO, "allot_qty": ZERO})
    for (_source, target), bucket in usage["mapped"].items():
        row = usage_by_target[target]
        row["boe_cif"] += bucket["boe_used_cif"]
        row["boe_qty"] += bucket["boe_used_quantity"]
        row["allot_cif"] += bucket["unlinked_allotment_cif"]
        row["allot_qty"] += bucket["unlinked_allotment_quantity"]

    items = []
    planned_cif_total = ZERO
    for plan in plans:
        planned_cif_total += _d(plan.planned_cif_fc)
        used = usage_by_target.get(plan.item_name_id, {})
        rule = plan.planning_rule
        items.append({
            "plan_id": plan.pk,
            "item_name": plan.item_name.name if plan.item_name else None,
            "import_item_id": plan.import_item_id,
            "serial_number": getattr(plan.import_item, "serial_number", None),
            "planned_quantity": _qty(plan.planned_quantity),
            "remaining_quantity": _qty(plan.remaining_quantity),
            "unit_price": _d(plan.unit_price),
            "planned_cif_fc": _cif(plan.planned_cif_fc),
            "remaining_cif_fc": _cif(plan.remaining_cif_fc),
            "actual_boe_quantity": _qty(used.get("boe_qty", ZERO)),
            "actual_boe_cif": _cif(used.get("boe_cif", ZERO)),
            "allotment_quantity": _qty(used.get("allot_qty", ZERO)),
            "allotment_cif": _cif(used.get("allot_cif", ZERO)),
            "rule_id": plan.planning_rule_id,
            "rule_name": getattr(rule, "name", None),
            "rule_effective_from": getattr(rule, "effective_from", None),
        })

    accounted = actual_used + planned_cif_total
    final_balance = total_cif - accounted
    return {
        "license_id": license_obj.pk,
        "license_number": license_obj.license_number,
        "kpis": {
            "license_total_cif": _cif(total_cif),
            "actual_boe_cif": _cif(boe_cif),
            "actual_allotment_cif": _cif(allot_cif),
            "total_actual_used_cif": _cif(actual_used),
            "actual_balance_cif": _cif(actual_balance),
            "new_planned_cif": _cif(planned_cif_total),
            "total_accounted_cif": _cif(accounted),
            "final_balance_cif": _cif(max(final_balance, ZERO)),
            "overdrawn_cif": _cif(max(-final_balance, ZERO)),
        },
        "items": items,
        "exceptions": [
            {
                "source": row["source"],
                "record_id": row["record_id"],
                "record_number": row["record_number"],
                "source_item_id": row["source_item_id"],
                "quantity": _qty(row["quantity"]),
                "cif_fc": _cif(row["cif_fc"]),
                "mapping_status": row["mapping_status"],
            }
            for row in usage["unmapped_usage"]
        ],
    }
