"""T-009: direct regression tests for planning capacity under SIGNED balances (OD-01).

Complements test_planning_capacity_od01.py (basic clamp table) and
test_od01_consumers.py (signed API output). Pins, as the code behaves today:

* exact return type and quantisation (``str(result)``) of
  ``plannable_capacity_cif`` and the two ``effective_planning_*`` helpers for
  Decimal / int / float / str / None / large inputs;
* a real allocation entry point (``LicenseValidationService.
  validate_sufficient_balance``) fed a licence whose financial balance is
  negative: zero plannable capacity, nothing can be planned, no exception, and
  the licence's own Available CIF stays negative (the floor never leaks back).

Entry point choice: validate_sufficient_balance is the simplest of the
plannable_capacity_cif call sites - it needs only a licence (no SION rules,
norms or import-item mappings) and exposes the clamped capacity in its message.
"""
from decimal import Decimal

import pytest
from django.test import TestCase

from apps.license.models import LicenseExportItemModel
from apps.license.services.balance_calculator import LicenseBalanceCalculator
from apps.license.services.planning_tolerances import (
    effective_planning_available_quantity,
    effective_planning_balance_cif,
    plannable_capacity_cif,
)
from apps.license.services.validation_service import LicenseValidationService
from apps.license.tests.test_balance_ledger_views import LicenseBalanceLedgerFixtureMixin


# (input, expected exact string form) - str() pins value AND quantisation.
PLANNABLE_CASES = [
    # negatives -> canonical Decimal("0.00")
    (Decimal("-5000.00"), "0.00"),
    (Decimal("-0.01"), "0.00"),
    (-1, "0.00"),
    (-1.5, "0.00"),
    ("-250.50", "0.00"),
    (Decimal("-99999999999999.99"), "0.00"),
    (Decimal("-1E+20"), "0.00"),
    (Decimal("-0"), "0.00"),
    # zero in every representation -> 0.00
    (Decimal("0"), "0.00"),
    (Decimal("0.00"), "0.00"),
    (0, "0.00"),
    (0.0, "0.00"),
    ("0", "0.00"),
    # None / empty string -> 0.00
    (None, "0.00"),
    ("", "0.00"),
    # positives are returned unchanged: NO re-quantisation to 2dp
    (Decimal("0.01"), "0.01"),
    (Decimal("1.5"), "1.5"),
    (Decimal("1.234567"), "1.234567"),
    (Decimal("100.00"), "100.00"),
    (Decimal("499.99"), "499.99"),
    (Decimal("500"), "500"),
    (7, "7"),
    (1.5, "1.5"),
    (0.1, "0.1"),                # float goes through str(), no binary noise
    ("250.50", "250.50"),
    ("3.0", "3.0"),
    # large magnitudes
    (Decimal("99999999999999.99"), "99999999999999.99"),
    (Decimal("123456789012345678901234567890.12"), "123456789012345678901234567890.12"),
    (10**18, "1000000000000000000"),
    (Decimal("1E+20"), "1E+20"),
]


@pytest.mark.parametrize(("value", "expected"), PLANNABLE_CASES)
def test_plannable_capacity_cif_type_value_and_quantisation(value, expected):
    result = plannable_capacity_cif(value)
    assert type(result) is Decimal
    assert result >= 0
    assert str(result) == expected


def test_plannable_capacity_cif_returns_same_decimal_object_when_positive():
    value = Decimal("42.10")
    assert plannable_capacity_cif(value) is value


def test_plannable_capacity_cif_applies_no_tolerance_unlike_effective_helper():
    # sub-500 residual survives the clamp; the effective helper zeroes it.
    assert plannable_capacity_cif(Decimal("499.99")) == Decimal("499.99")
    assert effective_planning_balance_cif(Decimal("499.99")) == Decimal("0.00")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("-0.01"), "-0.01"),          # negative passes through (excess signal)
        (Decimal("-5000.00"), "-5000.00"),
        (-3, "-3"),
        (Decimal("0"), "0.00"),
        (0, "0.00"),
        (None, "0.00"),
        ("", "0.00"),
        (Decimal("0.01"), "0.00"),
        (Decimal("499.99"), "0.00"),
        (499, "0.00"),
        (499.5, "0.00"),
        ("499.99", "0.00"),
        (Decimal("500"), "500"),              # exact boundary retained, not requantised
        (Decimal("500.00"), "500.00"),
        (500, "500"),
        (500.01, "500.01"),
        ("12345.67", "12345.67"),
        (Decimal("99999999999999.99"), "99999999999999.99"),
    ],
)
def test_effective_planning_balance_cif_boundaries(value, expected):
    result = effective_planning_balance_cif(value)
    assert type(result) is Decimal
    assert str(result) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("-0.001"), "-0.001"),        # negative passes through
        (-5, "-5"),
        (Decimal("0"), "0.000"),
        (None, "0.000"),
        ("", "0.000"),
        (Decimal("0.001"), "0.000"),
        (Decimal("199.999"), "0.000"),
        (199, "0.000"),
        (199.5, "0.000"),
        ("199.999", "0.000"),
        (Decimal("200"), "200"),              # exact boundary retained
        (Decimal("200.000"), "200.000"),
        (200, "200"),
        (200.001, "200.001"),
        (Decimal("123456789.123"), "123456789.123"),
    ],
)
def test_effective_planning_available_quantity_boundaries(value, expected):
    result = effective_planning_available_quantity(value)
    assert type(result) is Decimal
    assert str(result) == expected


class NegativeBalanceAllocationEntryPointTests(LicenseBalanceLedgerFixtureMixin, TestCase):
    """Real licence, BOE debit (15,000) above credit (10,000): balance -5,000."""

    SIGNED = Decimal("-5000.00")

    def setUp(self):
        company = self.make_company()
        self.licence = self.make_license(company)
        LicenseExportItemModel.objects.create(license=self.licence, cif_fc=Decimal("10000.00"))
        self.item = self.make_item(self.licence, 1)
        self.make_debit_row(self.make_boe(company), self.item, cif_fc=Decimal("15000.00"))

    def _assert_financial_figure_still_negative(self):
        self.assertEqual(
            LicenseBalanceCalculator.calculate_financial_balance(self.licence), self.SIGNED
        )
        self.assertEqual(Decimal(str(type(self.licence).objects.get(pk=self.licence.pk).get_balance_cif)), self.SIGNED)

    def test_fixture_precondition_balance_is_negative(self):
        self.assertLess(LicenseBalanceCalculator.calculate_financial_balance(self.licence), 0)

    def test_positive_requirement_is_rejected_with_zero_capacity(self):
        ok, message = LicenseValidationService.validate_sufficient_balance(
            self.licence, Decimal("100.00")
        )
        self.assertFalse(ok)
        # capacity reported is the floored 0.00, never the negative figure
        self.assertIn("Available: 0.00", message)
        self.assertNotIn("-5000", message)
        self.assertIn("Required: 100.00", message)
        self._assert_financial_figure_still_negative()

    def test_tiny_requirement_is_rejected_too(self):
        ok, message = LicenseValidationService.validate_sufficient_balance(
            self.licence, Decimal("0.01")
        )
        self.assertFalse(ok)
        self.assertIn("Available: 0.00", message)
        self._assert_financial_figure_still_negative()

    def test_zero_requirement_plans_nothing_and_does_not_raise(self):
        # capacity 0.00 < required 0 is False -> allowed; but nothing is planned.
        ok, message = LicenseValidationService.validate_sufficient_balance(
            self.licence, Decimal("0")
        )
        self.assertTrue(ok)
        self.assertEqual(message, "")
        self._assert_financial_figure_still_negative()

    def test_capacity_helper_on_live_licence_balance_is_zero_and_financial_stays_signed(self):
        raw = self.licence.get_balance_cif
        self.assertEqual(Decimal(str(raw)), self.SIGNED)
        self.assertEqual(plannable_capacity_cif(raw), Decimal("0.00"))
        # calling the floor must not mutate/leak into the financial figure
        self._assert_financial_figure_still_negative()
