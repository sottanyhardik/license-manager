"""The planning rules are the source of truth for a norm's pivot column order (priority, split members in order);
columns no rule outputs keep their stored order after them."""
from decimal import Decimal

import pytest

from apps.core.models import HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import PivotNormColumns, SionPlanningRule
from apps.license.services import pivot_rule_engine as engine
from apps.license.services.pivot_rule_engine import pivot_category_sort_key

pytestmark = pytest.mark.django_db


def _order(norm, names):
    return sorted(names, key=lambda n: pivot_category_sort_key(n, norm))


@pytest.fixture
def world():
    head = HeadSIONNormsModel.objects.create(name="PDC head")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="E126", is_active=True)
    item = {n: ItemNameModel.objects.get_or_create(name=n)[0] for n in ("FOOD FLAVOUR", "PALM KERNEL OIL", "OLIVE OIL")}
    PivotNormColumns.objects.update_or_create(norm_scope="E126", defaults={"position": 10, "categories": ["YEAST", "OLIVE OIL", "ALUMINIUM FOIL"]})

    def rule(name, priority, **kw):
        return SionPlanningRule.objects.create(sion=sion, name=name, unit="kg", max_unit_price=Decimal("1"), priority=priority,
                                               expression={"field": "HSN", "comparator": "STARTS_WITH", "value": "1"}, **kw)

    flavour = rule("FOOD FLAVOUR", 1, import_item=item["FOOD FLAVOUR"], strategy="STANDARD")
    veg = rule("VEG OIL", 2, strategy="SPLIT_BY_PERCENT")
    veg.percentage_rows.create(import_item=item["PALM KERNEL OIL"], percentage=Decimal("40"), unit_price=Decimal("1"), priority=1)
    veg.percentage_rows.create(import_item=item["OLIVE OIL"], percentage=Decimal("60"), unit_price=Decimal("1"), priority=2)
    engine.clear_cache()
    return {"flavour": flavour, "veg": veg, "sion": sion}


def test_planning_priority_and_split_members_lead_then_stored_columns(world):
    names = ["ALUMINIUM FOIL", "OLIVE OIL", "YEAST", "PALM KERNEL OIL", "FOOD FLAVOUR"]
    assert _order("E126", names) == ["FOOD FLAVOUR", "PALM KERNEL OIL", "OLIVE OIL", "YEAST", "ALUMINIUM FOIL"]


def test_reordering_the_planning_rules_reorders_the_columns_at_once(world):
    from apps.license.services.sion_rule_engine import SionRulePriorityService

    SionRulePriorityService.reorder(world["sion"].pk, [world["veg"].pk, world["flavour"].pk])  # bulk update: no modified_on
    names = ["YEAST", "FOOD FLAVOUR", "OLIVE OIL", "PALM KERNEL OIL"]
    assert _order("E126", names) == ["PALM KERNEL OIL", "OLIVE OIL", "FOOD FLAVOUR", "YEAST"]


def test_names_match_regardless_of_case(world):
    assert pivot_category_sort_key("olive oil", "E126") == pivot_category_sort_key("OLIVE OIL", "E126")


def test_effective_endpoint_names_the_rule_behind_each_column(world, client=None):
    from django.contrib.auth import get_user_model
    from rest_framework.test import APIClient

    api = APIClient()
    api.force_authenticate(get_user_model().objects.create_superuser(username="pdc", email="pdc@example.com", password="x"))
    body = api.get("/api/pivot-column-orders/effective/", {"norm": "e126"}).json()
    assert [(c["name"], c["source"], c["rule_name"]) for c in body["columns"]] == [
        ("FOOD FLAVOUR", "planning_rule", "FOOD FLAVOUR"),
        ("PALM KERNEL OIL", "planning_rule", "VEG OIL"),
        ("OLIVE OIL", "planning_rule", "VEG OIL"),
        ("YEAST", "stored_column", None),
        ("ALUMINIUM FOIL", "stored_column", None),
    ]
    assert api.get("/api/pivot-column-orders/effective/").status_code == 400

