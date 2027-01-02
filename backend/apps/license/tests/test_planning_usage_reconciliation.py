"""Usage reconciliation uses explicit source/target identities, never name families."""
from decimal import Decimal

from apps.license.services.planning_usage_reconciliation import reconcile_split_allocation


def test_split_reconciliation_moves_unused_theoretical_quantity_to_actual_commitment():
    result = reconcile_split_allocation(Decimal("100"), [
        {"key": "PKO", "theoretical_qty": Decimal("60")},
        {"key": "CHEESE", "theoretical_qty": Decimal("40")},
    ], {"PKO": Decimal("30"), "CHEESE": Decimal("70")})
    assert {row["key"]: row["reconciled_qty"] for row in result["rows"]} == {
        "PKO": Decimal("30"), "CHEESE": Decimal("70"),
    }
    assert result["group_excess_quantity"] == Decimal("0")
    assert result["manual_review_required"] is False


def test_reconciliation_reports_excess_instead_of_overplanning_source_capacity():
    result = reconcile_split_allocation(Decimal("100"), [
        {"key": "PKO", "theoretical_qty": Decimal("60")},
        {"key": "CHEESE", "theoretical_qty": Decimal("40")},
    ], {"PKO": Decimal("80"), "CHEESE": Decimal("50")})
    assert result["reconciled_total"] == Decimal("100")
    assert result["group_excess_quantity"] == Decimal("30")
    assert result["manual_review_required"] is True


def _ceiling(unit_price, remaining_qty, remaining_cif, balance):
    from types import SimpleNamespace
    from apps.license.services.planning_usage_reconciliation import apply_operational_cif_ceiling
    plan = SimpleNamespace(id=1, allocation_provenance={}, planning_rule_id=None, unit_price=Decimal(unit_price))
    row = {"remaining_quantity": Decimal(remaining_qty), "remaining_cif": Decimal(remaining_cif), "reconciliation_status": "OPEN"}
    apply_operational_cif_ceiling([(plan, row)], Decimal(balance))
    return row


def test_cif_short_keeps_quantity_down_to_rate_floor():
    # 1000 kg @ 10 = 10000 CIF needed; 6000 available -> rate 6/kg (>= 50% floor), all 1000 kg kept.
    row = _ceiling("10", "1000", "10000", "6000")
    assert (row["remaining_quantity"], row["remaining_cif"]) == (Decimal("1000"), Decimal("6000.00"))


def test_cif_short_below_rate_floor_cuts_quantity_to_floor():
    # 1000 kg @ 10; 2500 available; floor rate 5 -> 500 kg max, CIF 2500 -> 5/kg.
    row = _ceiling("10", "1000", "10000", "2500")
    assert (row["remaining_quantity"], row["remaining_cif"]) == (Decimal("500.000"), Decimal("2500.00"))


def test_effective_target_id_is_the_single_attribution_rule():
    from types import SimpleNamespace as NS
    from apps.license.services.planning_usage_reconciliation import effective_target_id
    assert effective_target_id(None) is None
    assert effective_target_id(NS(planning_target_item_id=None, planning_mapping_status="MAPPED_EXPLICIT")) is None
    # persisted target wins even with the stale status legacy BOEs carry
    assert effective_target_id(NS(planning_target_item_id=7, planning_mapping_status="UNMAPPED_AMBIGUOUS")) == 7
    assert effective_target_id(NS(planning_target_item_id=7, planning_mapping_status="MAPPED_EXPLICIT")) == 7
    assert effective_target_id(NS(planning_target_item_id=7, planning_mapping_status="INVALID_PERSISTED_TARGET")) is None
