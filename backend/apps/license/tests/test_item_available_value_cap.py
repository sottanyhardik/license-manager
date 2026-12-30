"""D-A: an item's available CIF is capped at max(licence balance, 0), in both
the single-item property and the batched resolver (kept in lock-step)."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from apps.license.models import LicenseImportItemsModel
from apps.license.services.condition_pool import _resolve_available_value

BAL = "apps.license.services.balance_calculator"


def _item(**kw):
    base = dict(id=1, license_id=7, cif_inr=Decimal("100"), cif_fc=Decimal("3661083.52"),
                condition_type="", license=SimpleNamespace(pk=7))
    base.update(kw)
    return SimpleNamespace(**base)


def test_bulk_attributed_value_capped_at_licence_balance():
    out = _resolve_available_value(_item(), {7: Decimal("12.92")}, {}, {1: Decimal("243456.90")})
    assert out == Decimal("12.92")


def test_bulk_attributed_value_below_balance_unchanged():
    out = _resolve_available_value(_item(), {7: Decimal("500.00")}, {}, {1: Decimal("243.90")})
    assert out == Decimal("243.90")


def test_bulk_zero_balance_gives_zero():
    out = _resolve_available_value(_item(), {7: Decimal("0")}, {}, {1: Decimal("243456.90")})
    assert out == Decimal("0")


def test_single_attributed_value_capped_at_licence_balance():
    item = _item()
    with patch(f"{BAL}.LicenseBalanceCalculator.calculate_financial_balance", return_value=Decimal("12.92")), \
         patch(f"{BAL}.ItemBalanceCalculator.has_item_attributed_cif", return_value=True), \
         patch(f"{BAL}.ItemBalanceCalculator.calculate_item_attributed_balance", return_value=Decimal("243456.90")):
        out = LicenseImportItemsModel.available_value_calculated.fget(item)
    assert out == Decimal("12.92")


def test_single_matches_bulk():
    item = _item()
    with patch(f"{BAL}.LicenseBalanceCalculator.calculate_financial_balance", return_value=Decimal("12.92")), \
         patch(f"{BAL}.ItemBalanceCalculator.has_item_attributed_cif", return_value=True), \
         patch(f"{BAL}.ItemBalanceCalculator.calculate_item_attributed_balance", return_value=Decimal("243456.90")):
        single = LicenseImportItemsModel.available_value_calculated.fget(item)
    bulk = _resolve_available_value(item, {7: Decimal("12.92")}, {}, {1: Decimal("243456.90")})
    assert single == bulk


def test_negative_licence_balance_gives_zero_in_single_and_bulk():
    item = _item()
    with patch(f"{BAL}.LicenseBalanceCalculator.calculate_financial_balance", return_value=Decimal("-5.00")), \
         patch(f"{BAL}.ItemBalanceCalculator.has_item_attributed_cif", return_value=True), \
         patch(f"{BAL}.ItemBalanceCalculator.calculate_item_attributed_balance", return_value=Decimal("100.00")):
        single = LicenseImportItemsModel.available_value_calculated.fget(item)
    bulk = _resolve_available_value(item, {7: Decimal("-5.00")}, {}, {1: Decimal("100.00")})
    assert single == bulk == Decimal("0")
