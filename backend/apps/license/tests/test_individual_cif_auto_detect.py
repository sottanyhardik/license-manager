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
