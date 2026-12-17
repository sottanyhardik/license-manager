"""Licence is 'individual value' when >=2 import rows carry CIF (override wins)."""
from types import SimpleNamespace
from apps.license.services.effective_cif_mode import (
    AUTO_INDIVIDUAL_MIN_CIF_ROWS, INDIVIDUAL_ITEM, LEGACY, licence_uses_individual_cif,
    resolve_effective_cif_mode,
)


def test_explicit_override_wins():
    assert licence_uses_individual_cif(SimpleNamespace(individual_item_cif_override=True)) is True
    assert licence_uses_individual_cif(SimpleNamespace(individual_item_cif_override=False)) is False


def test_unsaved_licence_without_override_is_licence_level():
    assert resolve_effective_cif_mode(SimpleNamespace(individual_item_cif_override=None, pk=None)) == LEGACY


def test_threshold_is_two_rows():
    assert AUTO_INDIVIDUAL_MIN_CIF_ROWS == 2
    assert INDIVIDUAL_ITEM != LEGACY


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
