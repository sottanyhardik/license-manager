"""Reconcile fixed theoretical plan lines with actual BOE/open-allotment usage.

This module is presentation-only: it never mutates ``LicenseItemPlan`` and it
does not participate in theoretical plan generation.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal, ROUND_DOWN

from apps.allotment.models import AllotmentItems
from apps.license.models import LicenseDetailsModel, LicenseItemPlan
from apps.license.services.planning_tolerances import (
    apply_remaining_plan_tolerance,
    effective_planning_balance_cif,
)


ZERO = Decimal("0")
CIF_QUANTUM = Decimal("0.01")
QTY_QUANTUM = Decimal("0.001")
def _usage_bucket():
    return {
        "boe_used_quantity": ZERO,
        "boe_used_cif": ZERO,
        "unlinked_allotment_quantity": ZERO,
        "unlinked_allotment_cif": ZERO,
    }


def reconcile_split_allocation(source_qty, theoretical_rows, utilization_by_item):
    """Reallocate one split group without changing its theoretical rows.

    Actual committed usage is a per-child minimum. Deficits are funded from
    unused theoretical allocation on sibling rows. Only committed usage above
    the parent source quantity produces group excess.
    """
    source_qty = Decimal(source_qty or 0)
    rows = [dict(row) for row in theoretical_rows]
    for row in rows:
        row["theoretical_qty"] = Decimal(row.get("theoretical_qty") or 0)
        row["committed_qty"] = Decimal(utilization_by_item.get(row["key"], 0) or 0)
        row["reconciled_qty"] = row["theoretical_qty"]

    for recipient in rows:
        needed = max(recipient["committed_qty"] - recipient["reconciled_qty"], ZERO)
        for donor in rows:
            if needed <= ZERO:
                break
            if donor["key"] == recipient["key"]:
                continue
            reducible = max(donor["reconciled_qty"] - donor["committed_qty"], ZERO)
            moved = min(needed, reducible)
            donor["reconciled_qty"] -= moved
            recipient["reconciled_qty"] += moved
            needed -= moved
        if needed > ZERO:
            spare = max(source_qty - sum((row["reconciled_qty"] for row in rows), ZERO), ZERO)
            added = min(needed, spare)
            recipient["reconciled_qty"] += added
            needed -= added
        if needed > ZERO:
            # Impossible to satisfy every actual commitment inside the parent
            # ceiling. Keep the operational plan capped; the unsatisfied
            # commitment is exposed as child/group excess for manual review.
            pass

    committed_total = sum((row["committed_qty"] for row in rows), ZERO)
    reconciled_total = sum((row["reconciled_qty"] for row in rows), ZERO)
    return {
        "rows": rows,
        "source_quantity": source_qty,
        "theoretical_total": sum((row["theoretical_qty"] for row in rows), ZERO),
        "committed_total": committed_total,
        "reconciled_total": reconciled_total,
        "group_excess_quantity": max(committed_total - source_qty, ZERO),
        "manual_review_required": committed_total > source_qty,
    }


def aggregate_license_usage(license_id: int, *, include_boe_diagnostics=False, resolve_groups=True) -> dict:
    """Return usage keyed by persisted source and canonical target identity.

    Product-name/family inference is deliberately forbidden.  Ambiguous
    history remains source-level and is surfaced, never silently assigned to
    a split target.
    """
    mapped = defaultdict(_usage_bucket)
    legacy_mapped = defaultdict(_usage_bucket)
    scoped_mapped = defaultdict(_usage_bucket)
    unmapped_by_source = defaultdict(_usage_bucket)
    unmapped = []
    boe_diagnostics = []

    # This is the licence-import-item boundary. Planning target mapping below
    # determines only child reconciliation; it cannot exclude a genuine BOE
    # debit from licence-level actual usage.
    from apps.license.models import LicenseDetailsModel
    from apps.license.services.item_usage import eligible_boe_debits_for_license
    license_obj = LicenseDetailsModel.objects.only("pk").get(pk=license_id)
    boe_rows = list(eligible_boe_debits_for_license(license_obj).select_related(
        "bill_of_entry__planning_target_item"
    ))
    allotment_rows = list(
        AllotmentItems.objects.filter(
            item__license_id=license_id,
            allotment__bill_of_entry__isnull=True,
            allotment__is_boe=False,
            is_boe=False,
        )
        .select_related("allotment", "item", "allotment__planning_target_item")
        .distinct()
    )
    scoped_boes = [row for row in boe_rows if row.child_membership_id or row.sr_number.confirmed_norm_parent_id]
    scoped_allotments = [
        row for row in allotment_rows if row.child_membership_id or row.item.confirmed_norm_parent_id
    ]
    scoped_attribution = {}
    if scoped_boes or scoped_allotments:
        from apps.license.services.norm_transaction_attribution import load_norm_attributions

        scoped_attribution = load_norm_attributions(scoped_boes, scoped_allotments)

    invalid_statuses = {"INVALID_PERSISTED_TARGET", "UNMAPPED_AMBIGUOUS", "UNMAPPED_NO_TARGET"}
    from apps.license.services.group_pool_targets import group_parent_map

    pool_parent = group_parent_map(license_id) if resolve_groups else {}
    for row in boe_rows:
        boe = row.bill_of_entry
        attribution = scoped_attribution.get(("BOE", row.pk))
        error = attribution.exception if attribution else None
        target = attribution.child_id if attribution else None
        member_id = attribution.child_membership_id if attribution else None
        if not target and not error and boe and boe.planning_mapping_status not in invalid_statuses:
            target = boe.planning_target_item_id
        target = pool_parent.get(target, target) if not member_id else target
        if include_boe_diagnostics:
            boe_diagnostics.append({
                "row_id": row.pk, "boe_id": boe.pk, "boe_number": boe.bill_of_entry_number,
                "source_item_id": row.sr_number_id, "target_item_id": target,
                "child_membership_id": member_id, "quantity": row.qty or ZERO, "cif": row.cif_fc or ZERO,
                "reason": None if target else error or (
                    boe.planning_mapping_status if boe.planning_mapping_status in invalid_statuses else "MISSING_PLANNING_TARGET"
                ),
            })
        if not target:
            bucket = unmapped_by_source[row.sr_number_id]
            bucket["boe_used_quantity"] += row.qty or ZERO
            bucket["boe_used_cif"] += row.cif_fc or ZERO
            unmapped.append({
                "source": "BOE", "record_id": row.id,
                "record_number": row.bill_of_entry.bill_of_entry_number if row.bill_of_entry else None,
                "source_item_id": row.sr_number_id, "planning_target_item_id": None,
                "quantity": row.qty or ZERO, "cif_fc": row.cif_fc or ZERO,
                "mapping_status": error or (boe.planning_mapping_status if boe else "UNMAPPED_AMBIGUOUS"),
            })
            continue
        buckets = (
            mapped[row.sr_number_id, target],
            scoped_mapped[row.sr_number_id, member_id] if member_id else legacy_mapped[row.sr_number_id, target],
        )
        for bucket in buckets:
            bucket["boe_used_quantity"] += row.qty or ZERO
            bucket["boe_used_cif"] += row.cif_fc or ZERO

    for row in allotment_rows:
        allotment = row.allotment
        attribution = scoped_attribution.get(("ALLOTMENT", row.pk))
        error = attribution.exception if attribution else None
        target = attribution.child_id if attribution else None
        member_id = attribution.child_membership_id if attribution else None
        if not target and not error and allotment and allotment.planning_mapping_status not in invalid_statuses:
            target = allotment.planning_target_item_id
        target = pool_parent.get(target, target) if not member_id else target
        if not target:
            bucket = unmapped_by_source[row.item_id]
            bucket["unlinked_allotment_quantity"] += row.qty or ZERO
            bucket["unlinked_allotment_cif"] += row.cif_fc or ZERO
            unmapped.append({
                "source": "ALLOTMENT", "record_id": row.id,
                "record_number": row.allotment.invoice if row.allotment else None,
                "source_item_id": row.item_id, "planning_target_item_id": None,
                "quantity": row.qty or ZERO, "cif_fc": row.cif_fc or ZERO,
                "mapping_status": error or (allotment.planning_mapping_status if allotment else "UNMAPPED_AMBIGUOUS"),
            })
            continue
        buckets = (
            mapped[row.item_id, target],
            scoped_mapped[row.item_id, member_id] if member_id else legacy_mapped[row.item_id, target],
        )
        for bucket in buckets:
            bucket["unlinked_allotment_quantity"] += row.qty or ZERO
            bucket["unlinked_allotment_cif"] += row.cif_fc or ZERO

    return {
        "mapped": dict(mapped),
        "legacy_mapped": dict(legacy_mapped),
        "scoped_mapped": dict(scoped_mapped),
        "unmapped_by_source": dict(unmapped_by_source),
        "unmapped_usage": unmapped,
        "boe_diagnostics": boe_diagnostics,
    }


def apply_operational_cif_ceiling(rows, balance_cif):
    """Cap future plan rows to the license's effective financial balance.

    ``rows`` must already have passed usage reconciliation and remaining-qty
    tolerance. The deterministic order is planning-rule priority, then plan
    id. Historical BOE/allotment values are intentionally untouched.
    """
    # Strategy Auto Plan already persisted a single canonical operational CIF
    # allocation. Reapplying the unrelated live financial balance here would
    # omit valid capped rows (for example the final WPC waterfall row) from
    # reconciliation and reporting. Use the persisted run snapshot exactly.
    strategy_openings = [
        Decimal(str((plan.allocation_provenance or {}).get("opening_operational_cif")))
        for plan, _row in rows
        if (plan.allocation_provenance or {}).get("opening_operational_cif") is not None
        and (plan.allocation_provenance or {}).get("operational_planned_cif") is not None
    ]
    if strategy_openings:
        # A strategy run normally writes one common opening snapshot to every
        # child.  Some historical rows predate that invariant, however.  This
        # service is used by read-only serializers, so an inconsistent legacy
        # snapshot must not make the entire licence unviewable.  Do not rewrite
        # a persisted plan or substitute a live balance (either would change
        # the historical plan): use the smallest recorded opening as the
        # deterministic, fail-closed reporting ceiling instead.
        #
        # Callers that need to surface the data-quality issue can inspect the
        # reconciliation diagnostic returned by ``reconcile_license_plans``.
        return min(strategy_openings)

    effective_balance = effective_planning_balance_cif(balance_cif)
    # A negative financial balance is an excess/manual-review condition, not
    # negative future planning capacity.  It must never create a negative
    # remaining quantity while this service is limiting future work.
    capacity = max(effective_balance, ZERO)
    for plan, row in sorted(
        rows,
        key=lambda pair: (
            (getattr(pair[0].planning_rule, "priority", None) or Decimal("999999"))
            if pair[0].planning_rule_id else Decimal("999999"),
            pair[0].id,
        ),
    ):
        current_cif = row["remaining_cif"]
        current_qty = row["remaining_quantity"]
        row["pre_balance_remaining_quantity"] = current_qty
        row["pre_balance_remaining_cif"] = current_cif
        allowed_cif = min(current_cif, capacity)
        adjustment = current_cif - allowed_cif
        if adjustment > ZERO:
            if plan.unit_price and plan.unit_price > ZERO:
                adjusted_qty = (allowed_cif / plan.unit_price).quantize(QTY_QUANTUM, rounding=ROUND_DOWN)
                adjusted_cif = (adjusted_qty * plan.unit_price).quantize(CIF_QUANTUM, rounding=ROUND_DOWN)
            elif current_cif > ZERO:
                adjusted_qty = (current_qty * allowed_cif / current_cif).quantize(QTY_QUANTUM, rounding=ROUND_DOWN)
                adjusted_cif = allowed_cif.quantize(CIF_QUANTUM, rounding=ROUND_DOWN)
            else:
                adjusted_qty = current_qty
                adjusted_cif = ZERO
            row["remaining_quantity"], row["remaining_cif"] = apply_remaining_plan_tolerance(
                adjusted_qty, adjusted_cif,
            )
            row["balance_cif_adjustment"] = adjustment
            if row["remaining_quantity"] == ZERO and row["reconciliation_status"] != "MANUAL_PLANNING_REQUIRED":
                row["reconciliation_status"] = "FULLY_UTILIZED"
        else:
            row["balance_cif_adjustment"] = ZERO
        capacity -= row["remaining_cif"]
    return effective_balance


def _actual_at_plan(plan):
    """Actual mapped quantity/CIF the SPLIT_BY_PERCENT planner already netted
    out of ``planned_quantity`` (recorded in provenance), else ``None``.

    That planner persists only the FUTURE quantity of a split child
    (target − actual), so the child's theoretical share is planned + actual.
    Plans without the recorded actual (legacy, zero-usage, STANDARD) keep
    ``planned_quantity`` as their theoretical quantity, exactly as before.
    """
    provenance = plan.allocation_provenance or {}
    if provenance.get("strategy") != "SPLIT_BY_PERCENT" or provenance.get("actual_target_quantity") is None:
        return None
    return (Decimal(str(provenance.get("actual_target_quantity") or 0)),
            Decimal(str(provenance.get("actual_target_cif") or 0)))


def _theoretical_quantity(plan):
    actual = _actual_at_plan(plan)
    planned = plan.planned_quantity or ZERO
    return planned + actual[0] if actual else planned


def _theoretical_cif(plan):
    actual = _actual_at_plan(plan)
    planned = plan.planned_cif_fc or ZERO
    return planned + actual[1] if actual else planned


def _committed_allocation_usage(plans):
    from apps.license.services.plan_enforcement import plan_line_status_for_many

    rows = {}
    for plan_id, balances in plan_line_status_for_many(plans).items():
        quantity = balances["original_quantity"]
        cif = balances["original_cif_fc"]
        used_qty = balances["used_quantity"]
        used_cif = balances["used_cif_fc"]
        remaining_qty = balances["remaining_quantity"]
        remaining_cif = balances["remaining_cif_fc"]
        excess_qty = max(used_qty - quantity, ZERO)
        excess_cif = max(used_cif - cif, ZERO)
        if excess_qty or excess_cif:
            status = "MANUAL_PLANNING_REQUIRED"
        elif not used_qty and not used_cif:
            status = "NOT_USED"
        elif not remaining_qty and not remaining_cif:
            status = "FULLY_UTILIZED"
        else:
            status = "PARTIALLY_UTILIZED"
        rows[plan_id] = {
            "planning_family": "UNIVERSAL_ALLOCATION",
            "mapping_status": "MAPPED_EXPLICIT" if used_qty or used_cif else "NO_ACTUAL_USAGE",
            "boe_used_quantity": balances["boe_quantity"],
            "boe_used_cif": balances["boe_cif_fc"],
            "unlinked_allotment_quantity": balances["allotted_quantity"],
            "unlinked_allotment_cif": balances["allotted_cif_fc"],
            "effective_used_quantity": used_qty,
            "effective_used_cif": used_cif,
            "percentage_theoretical_quantity": quantity,
            "percentage_theoretical_cif": cif,
            "theoretical_quantity": quantity,
            "theoretical_cif": cif,
            "reconciled_planned_quantity": quantity,
            "reconciled_planned_cif": cif,
            "adjusted_planned_cif": cif,
            "remaining_quantity": remaining_qty,
            "remaining_cif": remaining_cif,
            "raw_remaining_quantity": remaining_qty,
            "raw_remaining_cif": remaining_cif,
            "effective_remaining_quantity": remaining_qty,
            "effective_remaining_cif": remaining_cif,
            "available_balance_quantity": remaining_qty,
            "quantity_cap_applied": False,
            "excess_quantity": excess_qty,
            "excess_cif": excess_cif,
            "reconciliation_status": status,
            "planning_cif_reservation": remaining_cif,
        }
    return rows


def reconcile_license_plans(license_id: int, *, include_actual_utilization=False, exclude_plan_ids=()) -> dict:
    """Allocate family usage once across matching theoretical plan lines."""
    usage = aggregate_license_usage(license_id, include_boe_diagnostics=include_actual_utilization)
    plans = list(
        LicenseItemPlan.objects.filter(
            license_id=license_id,
            is_active=True,
            is_deleted=False,
            is_cancelled=False,
        )
        .select_related("item_name", "import_item__hs_code", "planning_rule")
        .order_by("id")
    )
    from apps.license.services.plan_enforcement import is_committed_allocation_plan

    committed_plans = [plan for plan in plans if is_committed_allocation_plan(plan)]
    plans = [plan for plan in plans if not is_committed_allocation_plan(plan)]
    from apps.license.services.planning_item_groups import current_norm_child_ids_for_plans

    scoped_plan_ids = current_norm_child_ids_for_plans(plans)
    scoped_plan_ids.update({plan.pk: plan.child_membership_id for plan in plans if plan.child_membership_id})
    scoped_plan_counts = Counter(
        (plan.import_item_id, scoped_plan_ids[plan.pk]) for plan in plans if plan.pk in scoped_plan_ids
    )
    manual_target_counts = Counter(
        (plan.import_item_id, plan.item_name_id) for plan in plans if plan.pk not in scoped_plan_ids
    )
    by_plan_id = {}
    groups = defaultdict(list)
    for plan in plans:
        groups[plan.import_item_id].append(plan)
    group_results = {}
    actual_keys_by_plan = {}
    for import_item_id, group_plans in groups.items():
        row_usage = {}
        usage_details = {}
        theoretical_rows = []
        fixed_group = any(plan.pk in scoped_plan_ids for plan in group_plans)
        for plan in group_plans:
            membership_id = scoped_plan_ids.get(plan.pk)
            # A generated line may represent several source rows.  New
            # canonical plans retain that immutable source list in provenance;
            # legacy rows conservatively use their persisted anchor.
            source_ids = (
                [plan.import_item_id] if membership_id
                else (plan.allocation_provenance or {}).get("source_item_ids") or [plan.import_item_id]
            )
            usage_map = usage["scoped_mapped"] if membership_id else usage["legacy_mapped"]
            target_id = membership_id or plan.item_name_id
            if include_actual_utilization:
                actual_keys_by_plan[plan.pk] = {
                    (bool(membership_id), int(source_id), target_id) for source_id in source_ids
                }
            ambiguous = scoped_plan_counts[plan.import_item_id, membership_id] > 1 or (
                not membership_id
                and "manual_requested_unit_price" in (plan.allocation_provenance or {})
                and manual_target_counts[plan.import_item_id, plan.item_name_id] > 1
            )
            available = _usage_bucket()
            for source_id in (source_ids if not ambiguous else ()):
                values = usage_map.get((int(source_id), target_id), _usage_bucket())
                for key in available:
                    available[key] += values[key]
            committed = available["boe_used_quantity"] + available["unlinked_allotment_quantity"]
            row_usage[plan.id] = committed
            usage_details[plan.id] = (source_ids, available, ambiguous)
            planned_qty = (plan.planned_quantity or ZERO) if membership_id else _theoretical_quantity(plan)
            theoretical_rows.append({"key": plan.id, "theoretical_qty": planned_qty})

        # A split may be anchored to one representative import item while its
        # planner basis is the matched import *group* quantity. For a complete
        # percentage split, the persisted theoretical total is that canonical
        # source ceiling (and is what Auto Plan's 100% invariant guarantees).
        total_planned = sum((row["theoretical_qty"] for row in theoretical_rows), ZERO)
        if fixed_group:
            source_quantity = group_plans[0].import_item.quantity or ZERO
            committed_total = sum(row_usage.values(), ZERO)
            allocation = {
                "rows": [
                    {**row, "committed_qty": row_usage[row["key"]], "reconciled_qty": row["theoretical_qty"]}
                    for row in theoretical_rows
                ],
                "source_quantity": source_quantity,
                "theoretical_total": total_planned,
                "committed_total": committed_total,
                "reconciled_total": total_planned,
                "group_excess_quantity": max(committed_total - source_quantity, ZERO),
                "manual_review_required": committed_total > source_quantity,
            }
        else:
            allocation = reconcile_split_allocation(total_planned, theoretical_rows, row_usage)
        group_results[import_item_id] = allocation
        allocated_by_id = {row["key"]: row for row in allocation["rows"]}
        for plan in group_plans:
            source_ids, available, ambiguous = usage_details[plan.id]
            committed_qty = row_usage[plan.id]
            committed_cif = available["boe_used_cif"] + available["unlinked_allotment_cif"]
            reconciled_qty = allocated_by_id[plan.id]["reconciled_qty"]
            # Preserve the persisted theoretical CIF when quantity did not
            # move (important for STANDARD/manual rows whose CIF is not
            # necessarily expressed as quantity × unit_price). Re-priced CIF
            # is specific to utilization-driven split reallocation.
            residual_qty = max(reconciled_qty - committed_qty, ZERO)
            # Historical commitments keep their authoritative BOE/allotment
            # CIF. Only newly available residual quantity uses the configured
            # planning price.
            reconciled_cif = committed_cif + residual_qty * (plan.unit_price or ZERO)
            # With no utilization-driven reallocation, retain a persisted CIF
            # that may come from STANDARD/manual semantics rather than price.
            # (A split child's theoretical share includes its actual-at-plan.)
            if plan.pk in scoped_plan_ids:
                reconciled_cif = plan.planned_cif_fc or ZERO
            elif committed_qty == ZERO and reconciled_qty == _theoretical_quantity(plan):
                reconciled_cif = _theoretical_cif(plan)
            raw_remaining_qty = residual_qty
            raw_remaining_cif = max(reconciled_cif - committed_cif, ZERO)
            remaining_qty, remaining_cif = apply_remaining_plan_tolerance(
                raw_remaining_qty, raw_remaining_cif,
            )
            excess_qty = max(committed_qty - reconciled_qty, ZERO)
            excess_cif = max(committed_cif - reconciled_cif, ZERO)
            if ambiguous or allocation["manual_review_required"] or excess_qty > ZERO or excess_cif > ZERO:
                status = "MANUAL_PLANNING_REQUIRED"
            elif remaining_qty == ZERO:
                status = "FULLY_UTILIZED"
            elif committed_qty == ZERO and committed_cif == ZERO:
                status = "NOT_USED"
            else:
                status = "PARTIALLY_UTILIZED"
            by_plan_id[plan.id] = {
                **available,
                "planning_family": None,
                "planning_target_item_id": plan.item_name_id,
                "mapping_status": (
                    "AMBIGUOUS_SCOPE_PLAN" if ambiguous
                    else "MAPPED_EXPLICIT" if committed_qty else "NO_ACTUAL_USAGE"
                ),
                "unmapped_actual_quantity": sum((
                    usage["unmapped_by_source"].get(int(source_id), _usage_bucket())["boe_used_quantity"]
                    + usage["unmapped_by_source"].get(int(source_id), _usage_bucket())["unlinked_allotment_quantity"]
                    for source_id in source_ids
                ), ZERO),
                "unmapped_actual_cif": sum((
                    usage["unmapped_by_source"].get(int(source_id), _usage_bucket())["boe_used_cif"]
                    + usage["unmapped_by_source"].get(int(source_id), _usage_bucket())["unlinked_allotment_cif"]
                    for source_id in source_ids
                ), ZERO),
                "effective_used_quantity": committed_qty,
                "effective_used_cif": committed_cif,
                "percentage_theoretical_quantity": allocated_by_id[plan.id]["theoretical_qty"],
                "percentage_theoretical_cif": reconciled_cif if plan.pk in scoped_plan_ids else _theoretical_cif(plan),
                "theoretical_quantity": reconciled_qty,
                "theoretical_cif": reconciled_cif,
                "reconciled_planned_quantity": reconciled_qty,
                "reconciled_planned_cif": reconciled_cif,
                "remaining_quantity": remaining_qty,
                "remaining_cif": remaining_cif,
                "raw_remaining_quantity": raw_remaining_qty,
                "raw_remaining_cif": raw_remaining_cif,
                "excess_quantity": excess_qty,
                "excess_cif": excess_cif,
                "reconciliation_status": status,
            }

    # Final operational quantity cap. A source import item's available
    # balance is shared by every plan target derived from it, so apply the
    # cap once in deterministic planning priority order rather than letting
    # each report independently clip a displayed grand total.
    quantity_capacity = {
        plan.import_item_id: max(Decimal(str(plan.import_item.available_quantity or 0)), ZERO)
        for plan in plans
    }
    for plan in sorted(
        plans,
        key=lambda value: (value.planning_rule_priority or 999999, value.pk),
    ):
        row = by_plan_id[plan.id]
        raw_qty = max(row["remaining_quantity"], ZERO)
        available_qty = quantity_capacity[plan.import_item_id]
        effective_qty = min(raw_qty, available_qty)
        row["raw_remaining_quantity"] = raw_qty
        row["available_balance_quantity"] = available_qty
        row["effective_remaining_quantity"] = effective_qty
        row["quantity_cap_applied"] = effective_qty < raw_qty
        if effective_qty < raw_qty:
            # Future CIF follows the quantity cap; historical committed CIF
            # is already represented separately above and is never rewritten.
            future_cif = row["remaining_cif"]
            effective_cif = (
                future_cif * effective_qty / raw_qty if raw_qty > ZERO else ZERO
            )
            row["remaining_quantity"] = effective_qty
            row["remaining_cif"] = effective_cif.quantize(CIF_QUANTUM)
        row["effective_remaining_cif"] = row["remaining_cif"]
        quantity_capacity[plan.import_item_id] = max(available_qty - effective_qty, ZERO)

    license_obj = LicenseDetailsModel.objects.get(pk=license_id)
    operational_snapshot_rows = [
        plan for plan in plans
        if (plan.allocation_provenance or {}).get("opening_operational_cif") is not None
        and (plan.allocation_provenance or {}).get("operational_planned_cif") is not None
    ]
    operational_snapshots = {
        Decimal(str(plan.allocation_provenance["opening_operational_cif"]))
        for plan in operational_snapshot_rows
    }
    raw_balance = license_obj.get_balance_cif
    live_balance = max(raw_balance, ZERO)
    from apps.license.models import LicenseExportItemModel
    from apps.license.services.percentage_group_solver import reduce_high_rate_first

    gross_cif = sum((Decimal(str(value or 0)) for value in LicenseExportItemModel.objects.filter(
        license_id=license_id
    ).values_list("cif_fc", flat=True)), ZERO)
    actual_cif = sum((bucket["boe_used_cif"] + bucket["unlinked_allotment_cif"] for bucket in usage["mapped"].values()), ZERO)
    actual_cif += sum((row["cif_fc"] for row in usage["unmapped_usage"]), ZERO)
    actual_balance_cif = max(gross_cif - actual_cif, ZERO)
    manual_opening_cif = min(live_balance, actual_balance_cif).quantize(CIF_QUANTUM, rounding=ROUND_DOWN)
    retained = [(plan, by_plan_id[plan.pk]) for plan in plans if plan.pk not in exclude_plan_ids]
    manual = [(plan, row) for plan, row in retained if "manual_requested_unit_price" in (plan.allocation_provenance or {})]
    legacy = [(plan, row) for plan, row in retained if "manual_requested_unit_price" not in (plan.allocation_provenance or {})]
    # Older plans lack the per-target baseline needed to credit transactions
    # against a reservation safely. Keep their saved CIF as the commitment.
    for plan, row in legacy:
        row["planning_cif_reservation"] = plan.planned_cif_fc or ZERO
    effective_balance_cif = apply_operational_cif_ceiling(legacy, live_balance)
    if manual:
        from apps.license.services.manual_plan_edit import reprice_manual_plans

        reprice_manual_plans(manual, max(manual_opening_cif - sum(
            (row["planning_cif_reservation"] for _, row in legacy), ZERO,
        ), ZERO))

    percentage_plans = [
        plan for plan in plans if plan.pk not in scoped_plan_ids
        and (plan.allocation_provenance or {}).get("strategy") == "SPLIT_BY_PERCENT"
        and "manual_requested_unit_price" not in (plan.allocation_provenance or {})
    ]
    other_plan_cif = sum((Decimal(str(plan.planned_cif_fc or 0)) for plan in plans if plan not in percentage_plans), ZERO)
    if percentage_plans:
        adjustment = reduce_high_rate_first(
            prior_sequence_cif=other_plan_cif,
            actual_balance_cif=actual_balance_cif,
            members=[{
                "plan_id": plan.id, "unit_rate": plan.unit_price or ZERO,
                "new_planned_qty": plan.planned_quantity or ZERO,
                "new_planned_cif": plan.planned_cif_fc or ZERO,
                "member_sequence": plan.planning_rule_priority or 0,
            } for plan in percentage_plans],
        )
        for member in adjustment["members"]:
            row = by_plan_id[member["plan_id"]]
            row.update({
                "adjusted_planned_cif": member["new_planned_cif"],
                "effective_unit_price": member["effective_unit_price"],
                "cif_cap_adjustment": member["cif_cap_reduction_cif"],
                "adjustment_reason": member["adjustment_reason"],
            })
    if include_actual_utilization and any(
        (plan.allocation_provenance or {}).get("percentage") is not None for plan in plans
    ):
        from apps.license.services.plan_actual_utilization import attach_actual_utilization

        attach_actual_utilization(license_obj, by_plan_id, actual_keys_by_plan, usage)

    committed_usage = _committed_allocation_usage(committed_plans)
    for plan in committed_plans:
        committed_usage[plan.pk]["planning_target_item_id"] = plan.item_name_id
    by_plan_id.update(committed_usage)
    return {
        "plans": by_plan_id,
        "groups": group_results,
        "unmapped_usage": usage["unmapped_usage"],
        "raw_balance_cif": raw_balance,
        "manual_opening_cif": manual_opening_cif,
        "effective_balance_cif": effective_balance_cif,
        "operational_snapshot_inconsistent": len(operational_snapshots) > 1,
    }
