"""Increment 17: E132 split/standalone invariants are checked by meaning, not by rule id (80/81 are production ids)."""
from decimal import Decimal

import pytest

from apps.core.models import HSCodeModel, ItemNameModel
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, SionPlanningRule,
)
from apps.license.services.e132_rule_invariants import check_rule_invariants
from apps.license.tests.sion_fixtures import make_e132_veg_oil_split

pytestmark = pytest.mark.django_db


def _hsn(prefix):
    return {"field": "HSN", "comparator": "STARTS_WITH", "value": prefix}


def _standalone(split, item_name, hsn_prefix, price, priority, exclude_split_text=True):
    """Standalone single-item rule. The shared split fixture also claims descriptions containing 'vegetable oil',
    so a truly independent rule must exclude that text as well as use its own HSN."""
    item = ItemNameModel.objects.get(name=item_name)
    conditions = [_hsn(hsn_prefix)]
    if exclude_split_text:
        conditions.append({"field": "PRODUCT_DESCRIPTION", "comparator": "NOT_CONTAINS", "value": "vegetable oil"})
    return SionPlanningRule.objects.create(
        sion=split.sion, name=item_name, unit="KG", max_unit_price=Decimal(price), priority=priority, is_active=True,
        import_item=item, expression={"operator": "AND", "conditions": conditions})


@pytest.fixture
def world():
    split = make_e132_veg_oil_split()                      # split matches HSN 1513*
    _standalone(split, "PALM KERNEL OIL", "1511", "1.80", 7)   # disjoint from the split
    _standalone(split, "CHEESE", "0406", "7.00", 4)
    return split


def test_invariants_hold_for_the_intended_setup(world):
    assert check_rule_invariants("E132") == ([], [])


def test_wrong_split_percentages_are_a_violation():
    split = make_e132_veg_oil_split(pko_pct="30", cheese_pct="70")
    _standalone(split, "PALM KERNEL OIL", "1511", "1.80", 7)
    _standalone(split, "CHEESE", "0406", "7.00", 4)
    problems, _ = check_rule_invariants("E132")
    assert any("percentage rows" in p for p in problems)


def test_missing_standalone_rule_is_a_violation():
    split = make_e132_veg_oil_split()
    _standalone(split, "CHEESE", "0406", "7.00", 4)        # no standalone PKO
    problems, _ = check_rule_invariants("E132")
    assert any("PALM KERNEL OIL" in p and "standalone" in p for p in problems)


def test_no_active_split_is_reported():
    make_e132_veg_oil_split(active=False)
    problems, _ = check_rule_invariants("E132")
    assert problems and "exactly one active" in problems[0]


def test_structural_overlap_without_a_real_line_is_only_a_warning():
    split = make_e132_veg_oil_split()
    _standalone(split, "PALM KERNEL OIL", "1513", "1.80", 7, exclude_split_text=False)   # overlaps the split on HSN 1513*
    _standalone(split, "CHEESE", "0406", "7.00", 4)
    problems, warnings = check_rule_invariants("E132")
    assert problems == []
    assert warnings and "would match" in warnings[0]


def test_real_line_claimed_by_split_and_standalone_is_a_violation():
    split = make_e132_veg_oil_split()
    _standalone(split, "PALM KERNEL OIL", "1513", "1.80", 7, exclude_split_text=False)
    _standalone(split, "CHEESE", "0406", "7.00", 4)
    lic = LicenseDetailsModel.objects.create(license_number="OVERLAP-1")
    LicenseExportItemModel.objects.create(license=lic, norm_class=split.sion, cif_fc=Decimal("100.00"))
    LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, description="Palm oil", unit="kg", quantity=Decimal("10.000"),
        available_quantity=Decimal("10.000"), hs_code=HSCodeModel.objects.create(hs_code="15132110", product_description="x"))
    problems, _ = check_rule_invariants("E132")
    assert any("real import line" in p and "split" in p for p in problems)
