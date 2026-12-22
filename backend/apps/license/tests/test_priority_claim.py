"""First successful priority match owns a source item; lower rules never claim it again."""
from decimal import Decimal

import pytest

from apps.core.models import HSCodeModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, SionPlanningRule
from apps.license.services.sion_planning_execution import SionPlanningExecutionService

pytestmark = pytest.mark.django_db


def _world(tag):
    head = HeadSIONNormsModel.objects.create(name=f"claim {tag}")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class=f"CL{tag}{head.pk}")
    licence = LicenseDetailsModel.objects.create(license_number=f"CLAIM-{tag}-{head.pk}")
    hsn = HSCodeModel.objects.create(hs_code="18031000", product_description="Cocoa")
    return head, sion, licence, hsn


def _item(licence, hsn, serial, desc, qty="7.000"):
    return LicenseImportItemsModel.objects.create(
        license=licence, serial_number=serial, hs_code=hsn, description=desc,
        quantity=Decimal(qty), available_quantity=Decimal(qty),
    )


def _rule(sion, name, priority, target, expr_value, field="HSN", price="10.00"):
    return SionPlanningRule.objects.create(
        sion=sion, name=name, import_item=target, priority=priority, max_unit_price=Decimal(price),
        expression={"field": field, "comparator": "CONTAINS", "value": expr_value},
    )


def _lines(licence, sion):
    lines, _r, _m = SionPlanningExecutionService._compute_license(
        licence, sion, preview=False, force_plan=True, operational_balance_cif=Decimal("1000.00"),
    )
    return lines


def test_higher_rule_output_blocks_lower_rule_for_the_same_source_item():
    head, sion, licence, hsn = _world("A")
    item = _item(licence, hsn, 1, "Cocoa Paste")
    yeast = ItemNameModel.objects.create(name=f"YEAST {head.pk}")
    flavour = ItemNameModel.objects.create(name=f"FLAVOUR {head.pk}")
    _rule(sion, "YEAST", 1, yeast, "1803")
    _rule(sion, "FLAVOUR", 2, flavour, "1803")
    lines = _lines(licence, sion)
    assert [(l["import_item"], l["planning_rule_priority"]) for l in lines] == [(item.pk, 1)]


def test_lower_rule_still_evaluates_items_the_higher_rule_did_not_match():
    head, sion, licence, hsn = _world("B")
    _item(licence, hsn, 1, "Cocoa Paste")
    other = _item(licence, hsn, 2, "Flavour concentrate")
    yeast = ItemNameModel.objects.create(name=f"YEAST {head.pk}")
    flavour = ItemNameModel.objects.create(name=f"FLAVOUR {head.pk}")
    _rule(sion, "YEAST", 1, yeast, "Paste", field="PRODUCT_DESCRIPTION")
    _rule(sion, "FLAVOUR", 2, flavour, "Flavour", field="PRODUCT_DESCRIPTION")
    by_item = {l["import_item"]: l["planning_rule_priority"] for l in _lines(licence, sion)}
    assert by_item[other.pk] == 2 and sorted(by_item.values()) == [1, 2]


def test_a_matching_rule_claims_the_item_even_when_it_emits_nothing():
    """BUSINESS RULE: first match locks the source item; a rule with no resolvable output must not leak it downstream."""
    head, sion, licence, hsn = _world("C")
    _item(licence, hsn, 1, "Cocoa Paste")
    flavour = ItemNameModel.objects.create(name=f"FLAVOUR {head.pk}")
    _rule(sion, "UNLINKED", 1, None, "1803")       # no target item: emits nothing in preview
    _rule(sion, "FLAVOUR", 2, flavour, "1803")
    lines, _r, _m = SionPlanningExecutionService._compute_license(
        licence, sion, preview=True, force_plan=True, operational_balance_cif=Decimal("1000.00"),
    )
    assert lines == []
