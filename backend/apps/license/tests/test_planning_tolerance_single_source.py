"""Increment 4 (C6): planning tolerances have one definition each; values unchanged."""
from decimal import Decimal

from apps.license.services import item_pivot_item_summary, plan_normalization, planning_tolerances as t


def test_status_tolerance_single_source_and_value_unchanged():
    assert t.PLANNING_STATUS_QTY_TOLERANCE == Decimal("10.000")
    assert item_pivot_item_summary.PLANNING_QTY_TOLERANCE is t.PLANNING_STATUS_QTY_TOLERANCE
    assert plan_normalization.PLANNING_TOLERANCE is t.PLANNING_STATUS_QTY_TOLERANCE


def test_other_tolerances_unchanged():
    assert (t.PLANNING_AVAILABLE_QTY_TOLERANCE, t.PLANNING_BALANCE_CIF_TOLERANCE, t.PLANNING_REMAINING_QTY_TOLERANCE) == (
        Decimal("200.000"), Decimal("500.00"), Decimal("100.000"))


def test_status_boundary_remaining_equal_tolerance_is_planned():
    s = item_pivot_item_summary.determine_planning_status
    z = Decimal("0.000"); zc = Decimal("0.00")
    kw = dict(over_utilized_qty=z, over_utilized_cif=zc, over_planned_qty=z, over_planned_cif=zc)
    assert s(planned_qty=Decimal("90"), available_qty=Decimal("100"), **kw) == "planned"
    assert s(planned_qty=Decimal("89.999"), available_qty=Decimal("100"), **kw) == "partially_planned"


def test_cif_short_rate_floor_is_half_of_rule_price():
    assert t.CIF_SHORT_RATE_FLOOR == Decimal("0.50")
