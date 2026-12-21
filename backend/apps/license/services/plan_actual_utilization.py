"""Read-only percentage entitlement reconciliation for the expanded plan row."""
from collections import Counter, defaultdict
from decimal import Decimal

from django.db.models import Exists, OuterRef, Sum

from apps.license.services.balance_calculator import ItemBalanceCalculator, quantize_2dp
from apps.license.services.item_usage import eligible_boe_debits_for_license


def _invoice_sources_requiring_attribution(license_obj, item_ids):
    """Find direct sales whose quantity and CIF lack eligible BOE coverage."""
    from apps.reconciliation.models import InvoiceBOEAllocation

    boe_debits = eligible_boe_debits_for_license(license_obj)
    # A visible legacy BOE link on the same source represents the invoice.
    legacy_coverage = Exists(boe_debits.filter(
        bill_of_entry__license_trades=OuterRef("trade_id"),
        sr_number_id=OuterRef("sr_number_id"),
    ))
    formal_coverage = Exists(
        InvoiceBOEAllocation.objects.filter(
            trade_line_id=OuterRef("pk"),
            status=InvoiceBOEAllocation.STATUS_ACTIVE,
            is_current=True,
            row_details__sr_number_id=OuterRef("sr_number_id"),
            row_details_id__in=boe_debits.order_by().values("pk"),
        )
        .order_by()
        .values("trade_line_id")
        .annotate(qty=Sum("allocated_qty"), cif=Sum("allocated_cif_fc"))
        .filter(qty__gte=OuterRef("qty_kg"), cif__gte=OuterRef("cif_fc"))
    )
    # This uses the canonical direct-sale population, which excludes paired
    # transfers. Coverage checks only decide whether attribution is complete.
    return set(
        ItemBalanceCalculator._direct_sale_quantity_rows(item_ids=item_ids)
        .exclude(qty_kg__lte=0, cif_fc__lte=0)
        .filter(~legacy_coverage, ~formal_coverage)
        .values_list("sr_number_id", flat=True)
    )


def attach_actual_utilization(license_obj, rows, keys_by_plan, usage):
    """Expose existing BOE attribution only where it identifies one plan line."""
    key_counts = Counter(key for keys in keys_by_plan.values() for key in keys)
    unmapped_sources = {
        record["source_item_id"] for record in usage["unmapped_usage"] if record["source"] == "BOE"
    }
    units = dict(license_obj.import_license.values_list("pk", "unit"))
    invoice_sources = _invoice_sources_requiring_attribution(license_obj, units)
    usage_by_scope = {True: usage["scoped_mapped"], False: usage["legacy_mapped"]}
    boes_by_source = defaultdict(list)
    for record in usage.get("boe_diagnostics", ()):
        boes_by_source[record["source_item_id"]].append(record)
    for plan_id, keys in keys_by_plan.items():
        buckets = {key: usage_by_scope[key[0]].get(key[1:], {}) for key in keys}
        sources = {source_id for _, source_id, _ in keys}
        unit_set = {(units.get(source_id) or "").strip().upper() for source_id in sources}
        if len(unit_set) != 1 or "" in unit_set:
            reason = "UNIT_MISMATCH"
        elif sources & invoice_sources:
            reason = "INVOICE_ATTRIBUTION_REQUIRED"
        elif (
            any(target_id is None for _, _, target_id in keys)
            or sources & unmapped_sources
            or any(
                key_counts[key] > 1 and (bucket.get("boe_used_quantity") or bucket.get("boe_used_cif"))
                for key, bucket in buckets.items()
            )
        ):
            reason = "BOE_ATTRIBUTION_REQUIRED"
        else:
            reason = None
        unresolved = []
        missing_plan_target = any(target_id is None for _, _, target_id in keys)
        for record in sorted(
            (record for source in sources for record in boes_by_source[source]), key=lambda row: row["row_id"],
        ):
            source = record["source_item_id"]
            target = record["target_item_id"]
            membership = record["child_membership_id"]
            key = (bool(membership), source, membership or target)
            diagnostic_reason = record["reason"]
            if not diagnostic_reason and key in keys and key_counts[key] > 1:
                diagnostic_reason = "MULTIPLE_PLANNING_LINES"
            if not diagnostic_reason and missing_plan_target and key_counts[key] == 0:
                diagnostic_reason = "MISSING_PLAN_TARGET"
            if diagnostic_reason:
                unresolved.append({
                    **record,
                    "reason": diagnostic_reason,
                    "quantity": str(record["quantity"]),
                    "cif": str(record["cif"]),
                })
        rows[plan_id]["actual_utilization"] = {
            "issue": reason,
            "unresolved_boes": unresolved,
            "boe_used_quantity": sum((bucket.get("boe_used_quantity", 0) for bucket in buckets.values()), Decimal("0")),
            "boe_used_cif": sum((bucket.get("boe_used_cif", 0) for bucket in buckets.values()), Decimal("0")),
        }


def percentage_utilization(target_qty, target_cif, usage):
    """Return signed balances at the same precision as the displayed targets."""
    issue = usage["issue"] if usage else "USAGE_UNAVAILABLE"
    if target_qty is None or target_cif is None:
        issue = "TARGET_ATTRIBUTION_REQUIRED"
    result = {
        "target_quantity": f"{target_qty:.3f}" if target_qty is not None else None,
        "target_cif": str(quantize_2dp(target_cif)) if target_cif is not None else None,
        "utilized_quantity": None,
        "utilized_cif": None,
        "remaining_quantity": None,
        "remaining_cif": None,
        "over_utilized": None,
        "issue": issue,
    }
    if issue:
        records = usage.get("unresolved_boes", ()) if usage else ()
        if records:
            result["boe_diagnostics"] = {
                "count": len(records),
                "quantity": str(sum((Decimal(row["quantity"]) for row in records), Decimal("0"))),
                "cif": str(quantize_2dp(sum((Decimal(row["cif"]) for row in records), Decimal("0")))),
                "records": records,
            }
        return result

    qty = usage["boe_used_quantity"].quantize(Decimal("0.001"))
    # Round the aggregate once so the displayed cents reconcile exactly.
    cif = quantize_2dp(usage["boe_used_cif"])
    remaining_qty = Decimal(result["target_quantity"]) - qty
    remaining_cif = Decimal(result["target_cif"]) - cif
    # No quantity left means no CIF can still be used for this product: an unspent CIF
    # residual is not entitlement. Negative (over-used) CIF stays visible.
    if remaining_qty <= 0 and remaining_cif > 0:
        remaining_cif = Decimal("0.00")
    return {
        **result,
        "utilized_quantity": str(qty),
        "utilized_cif": str(cif),
        "remaining_quantity": str(remaining_qty),
        "remaining_cif": str(remaining_cif),
        "over_utilized": usage["boe_used_quantity"] > target_qty or usage["boe_used_cif"] > target_cif,
    }
