"""Operational planner tolerances.

These helpers affect planner completion/status only.  They deliberately do
not mutate model balances or participate in theoretical plan generation.
"""
from decimal import Decimal


PLANNING_AVAILABLE_QTY_TOLERANCE = Decimal("200.000")
PLANNING_BALANCE_CIF_TOLERANCE = Decimal("500.00")
PLANNING_REMAINING_QTY_TOLERANCE = Decimal("100.000")
# Pivot/Item-summary status: a planned item whose unplanned remainder is <= this is "planned", else "partially_planned".
# Single definition (was duplicated in item_pivot_item_summary and plan_normalization).
# CONFLICT C6 (docs/clean-rules/CONFLICTING_RULES.md): planner 200/500, reconciliation 100 and this 10 disagree;
# values are unchanged pending owner approval of one regime.
PLANNING_STATUS_QTY_TOLERANCE = Decimal("10.000")
# CIF-short policy (owner decision 2027-01-01): keep the planned quantity and lower the effective rate, but never below
# this share of the rule price. Beyond it the quantity is reduced so the rate stays at the floor.
CIF_SHORT_RATE_FLOOR = Decimal("0.50")


def _decimal(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return value if isinstance(value, Decimal) else Decimal(str(value))


def effective_planning_available_quantity(value) -> Decimal:
    """Return zero for a non-negative quantity residual strictly below 200."""
    value = _decimal(value)
    if Decimal("0") <= value < PLANNING_AVAILABLE_QTY_TOLERANCE:
        return Decimal("0.000")
    return value


def effective_planning_balance_cif(value) -> Decimal:
    """Return zero for a non-negative CIF residual strictly below 500."""
    value = _decimal(value)
    if Decimal("0") <= value < PLANNING_BALANCE_CIF_TOLERANCE:
        return Decimal("0.00")
    return value


def apply_remaining_plan_tolerance(quantity, cif) -> tuple[Decimal, Decimal]:
    """Ignore a strictly-positive final plan residual below 100 quantity.

    Negative values are genuine excess signals and the exact 100 boundary is
    intentionally retained. The raw/model values are never mutated.
    """
    quantity = _decimal(quantity)
    cif = _decimal(cif)
    if Decimal("0") < quantity < PLANNING_REMAINING_QTY_TOLERANCE:
        return Decimal("0.000"), Decimal("0.00")
    return quantity, cif
