"""Item Report unit price is divided in Decimal (BUSINESS-RULE CHANGE: float division removed, owner-requested 2026-12-28).

Callers pass floats converted from Decimal columns, so the helper re-reads them via their shortest decimal form.
The JSON output stays a plain number.
"""
from decimal import Decimal

import pytest

from apps.license.services.item_report_financials import item_report_unit_price


def test_cif_per_unit_is_exact_where_float_division_drifts():
    assert 0.3 / 0.1 == 2.9999999999999996  # the float behaviour this replaces
    assert item_report_unit_price(0.1, 0.3, 0, 0) == 3.0


def test_available_balance_fallback_is_exact():
    assert 0.3 / 0.1 == 2.9999999999999996
    assert item_report_unit_price(0, 0, 0.1, 0.3) == 3.0


@pytest.mark.parametrize("args,expected", [
    ((10, 1000, 5, 50), 100.0),               # cif / quantity wins when both usable
    ((0, 1000, 5, 50), 10.0),                 # quantity 0 -> live fallback
    ((10, 0, 5, 50), 10.0),                   # cif 0 -> live fallback
    ((0, 0, 0, 50), 0),                       # nothing usable
    ((Decimal("3.000"), Decimal("1000.00"), 0, 0), 333.3333333333333),
])
def test_unchanged_cases_and_decimal_inputs(args, expected):
    value = item_report_unit_price(*args)
    assert value == expected
    assert isinstance(value, (int, float))
