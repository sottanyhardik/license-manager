"""Editable pivot rules: seeded from the code defaults, honoured by the classifiers, cache-aware."""
import pytest
from django.core.exceptions import ValidationError

from apps.license.models import PivotCategoryRule
from apps.license.services import pivot_rule_engine as engine
from apps.license.services.a3627_classifier import registry_version
from apps.license.services.pivot_rule_defaults import default_rules
from apps.license.services.product_classification import classify_product

pytestmark = pytest.mark.django_db


def test_migration_seeds_every_default_rule():
    assert PivotCategoryRule.objects.count() == len(default_rules())
    assert set(PivotCategoryRule.objects.values_list("norm_scope", flat=True)) == {"", "A3627", "C969"}


def test_editing_a_generic_rule_changes_classification_and_report_version():
    assert classify_product("15131100", "coconut oil", "E5") == "PKO"
    before = registry_version()

    rule = PivotCategoryRule.objects.get(norm_scope="", category="PKO")
    rule.category = "COCONUT PRODUCTS"
    rule.save()

    assert classify_product("15131100", "coconut oil", "E5") == "COCONUT PRODUCTS"
    assert registry_version() != before


def test_deactivating_a_rule_stops_it_matching():
    PivotCategoryRule.objects.filter(norm_scope="", category="PKO").update(is_active=False)
    engine.clear_cache()
    assert classify_product("15131100", "coconut oil", "E5") is None


def test_a_new_rule_can_claim_a_line_for_an_a3627_licence():
    assert classify_product("2501", "common salt", "A3627") is None
    PivotCategoryRule.objects.create(
        norm_scope="A3627", priority=1, category="SALT", key="TEST.SALT",
        condition={"operator": "AND", "conditions": [{"op": "hsn_prefix", "value": ["2501"]}]},
    )
    assert classify_product("2501", "common salt", "A3627") == "SALT"


def test_an_ambiguous_rule_leaves_the_line_unclassified():
    PivotCategoryRule.objects.create(
        norm_scope="", priority=1, category="", outcome="AMBIGUOUS", key="TEST.AMB",
        condition={"op": "text_any", "value": ["mystery"]},
    )
    assert classify_product("15131100", "mystery coconut oil", "E5") is None


@pytest.mark.parametrize("bad", [
    {"op": "nope", "value": ["x"]},
    {"op": "hsn_prefix", "value": []},
    {"operator": "NOT", "conditions": []},
    {"op": "phrase_regex", "value": ["("]},
    "text",
])
def test_invalid_conditions_are_rejected(bad):
    with pytest.raises(ValidationError):
        engine.validate_condition(bad)


def test_every_default_condition_is_valid():
    for rule in default_rules():
        engine.validate_condition(rule.condition)
        for signal in rule.multi_signals:
            engine.validate_condition(signal)


# --- column display order ---------------------------------------------------------------

from apps.license.models import PivotNormColumns  # noqa: E402
from apps.license.services.product_classification import pivot_category_sort_key  # noqa: E402


def test_migration_seeds_the_display_order_of_every_configured_norm():
    assert list(PivotNormColumns.objects.values_list("norm_scope", flat=True)) == ["A3627", "E1", "E126", "E132", "C969"]
    assert PivotNormColumns.objects.get(norm_scope="E126").categories == ["YEAST", "FOOD FLAVOUR", "PALM KERNEL OIL", "OLIVE OIL", "ALUMINIUM FOIL"]


def test_editing_a_norm_order_re_sorts_its_columns_and_changes_the_report_version():
    names = ["YEAST", "FOOD FLAVOUR", "PALM KERNEL OIL", "OLIVE OIL", "ALUMINIUM FOIL"]
    assert sorted(names, key=lambda n: pivot_category_sort_key(n, "E126")) == names
    before = registry_version()

    row = PivotNormColumns.objects.get(norm_scope="E126")
    row.categories = list(reversed(names))
    row.save()

    assert sorted(names, key=lambda n: pivot_category_sort_key(n, "E126")) == list(reversed(names))
    assert registry_version() != before


def test_moving_a_norm_block_and_unlisted_categories_follow_the_listed_ones():
    PivotNormColumns.objects.filter(norm_scope="C969").update(position=1)  # ahead of A3627 (10)
    PivotNormColumns.objects.get(norm_scope="C969").save()
    assert pivot_category_sort_key("RADIATOR", "C969")[0] < pivot_category_sort_key("RUTILE", "A3627")[0]
    # a category a norm does not list sorts after the listed ones, by its fallback order
    assert pivot_category_sort_key("SUGAR", "E126") > pivot_category_sort_key("ALUMINIUM FOIL", "E126")
    assert pivot_category_sort_key("SUGAR", "E126")[0] == pivot_category_sort_key("PALM KERNEL OIL", "E126")[0]


def test_a_norm_without_a_row_comes_after_every_block():
    last_block = max(pivot_category_sort_key("SUGAR", n)[0] for n in ("A3627", "E1", "E126", "E132", "C969"))
    assert pivot_category_sort_key("SUGAR", "E5")[0] == last_block + 1
