"""Licence is 'individual value' when >=2 import rows carry CIF (override wins)."""
from types import SimpleNamespace
from apps.license.services.effective_cif_mode import (
    INDIVIDUAL_ITEM, LEGACY, has_adjacent_cif_rows, licence_uses_individual_cif,
    resolve_effective_cif_mode,
)


def test_explicit_override_wins():
    assert licence_uses_individual_cif(SimpleNamespace(individual_item_cif_override=True)) is True
    assert licence_uses_individual_cif(SimpleNamespace(individual_item_cif_override=False)) is False


def test_unsaved_licence_without_override_is_licence_level():
    assert resolve_effective_cif_mode(SimpleNamespace(individual_item_cif_override=None, pk=None)) == LEGACY


def test_repeated_first_row_pattern_is_not_individual():
    # list built 3x: CIF on rows 1, 41, 81 only (3011008322)
    rows = [(n, n in (1, 41, 81)) for n in range(1, 121)]
    assert has_adjacent_cif_rows(rows) is False


def test_single_cif_row_is_not_individual():
    assert has_adjacent_cif_rows([(1, True), (2, False), (3, False)]) is False


def test_consecutive_cif_rows_are_individual():
    assert has_adjacent_cif_rows([(1, True), (2, True), (3, True)]) is True
    assert has_adjacent_cif_rows([(1, False), (2, True), (3, True), (4, True)]) is True


def test_duplicate_serials_do_not_fake_adjacency():
    assert has_adjacent_cif_rows([(1, True), (1, True), (2, False)]) is False


def test_individual_zero_cif_row_is_capped_at_licence_balance_not_export_cif():
    from decimal import Decimal
    from unittest.mock import patch
    from apps.license.services.effective_cif_mode import project_effective_item_cif

    licence = SimpleNamespace(individual_item_cif_override=True, pk=1, get_balance_cif=Decimal("256164.66"))
    zero_cif_item = SimpleNamespace(pk=5, cif_fc=Decimal("0"))
    with patch("apps.license.services.balance_calculator.ItemBalanceCalculator.calculate_item_balance",
               return_value=Decimal("949764.66")):
        proj = project_effective_item_cif(licence=licence, item=zero_cif_item, legacy_row_balance=Decimal("0"))
    assert proj.effective_row_balance == Decimal("256164.66")

    cif_item = SimpleNamespace(pk=6, cif_fc=Decimal("1000"))
    with patch("apps.license.services.balance_calculator.ItemBalanceCalculator.calculate_item_balance",
               return_value=Decimal("900000")):
        proj = project_effective_item_cif(licence=SimpleNamespace(individual_item_cif_override=True, pk=1, get_balance_cif=Decimal("256164.66")),
                                          item=cif_item, legacy_row_balance=Decimal("0"))
    assert proj.effective_row_balance == Decimal("256164.66")


def test_ledger_screenshot_licences():
    # 0310837898: CIF on row 1 only; 0310834296: row 1 empty, rows 2-8 CIF;
    # 0310834960: rows 1-8 all carry CIF.
    assert has_adjacent_cif_rows([(n, n == 1) for n in range(1, 11)]) is False
    assert has_adjacent_cif_rows([(n, n >= 2) for n in range(1, 9)]) is True
    assert has_adjacent_cif_rows([(n, True) for n in range(1, 9)]) is True


def test_percent_pool_skipped_when_apply_pool_false():
    from decimal import Decimal
    from apps.license.services.condition_pool import _resolve_available_value

    item = SimpleNamespace(id=1, license_id=7, cif_inr=Decimal("1"), cif_fc=Decimal("0"),
                           condition_type="2%", license=SimpleNamespace(pk=7))
    bal, pools = {7: Decimal("282403.50")}, {7: {"2%": Decimal("0")}}
    assert _resolve_available_value(item, bal, pools, {}) == Decimal("0")
    assert _resolve_available_value(item, bal, pools, {}, apply_pool=False) == Decimal("282403.50")
