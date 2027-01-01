"""rule_catalog: list + explain, read-only, Decimal, E132 40/60 fixture."""
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.license.models import PivotCategoryRule, SionPlanningPercentageRow, SionPlanningRule
from apps.license.services.sion import rule_catalog
from apps.license.tests.sion_fixtures import make_e132_veg_oil_split

pytestmark = pytest.mark.django_db


def test_list_returns_both_kinds_and_filters():
    make_e132_veg_oil_split()
    PivotCategoryRule.objects.create(norm_scope="E132", stage=1, priority=1, category="Oils",
                                     condition={"op": "always"}, key="t")
    both = rule_catalog.list_rules("e132")
    kinds = {r.kind for r in both}
    assert kinds == {"planning", "pivot"}
    assert {r.kind for r in rule_catalog.list_rules("E132", kinds=("planning",))} == {"planning"}
    assert all(r.norm == "E132" for r in both)


def test_list_split_rows_are_decimal():
    make_e132_veg_oil_split()
    (r,) = rule_catalog.list_rules("E132", kinds=("planning",))
    assert [s.percentage for s in r.split_rows] == [Decimal("40.00"), Decimal("60.00")]
    assert all(isinstance(s.percentage, Decimal) for s in r.split_rows)


def test_inactive_rules_hidden_by_default():
    make_e132_veg_oil_split(active=False)
    assert rule_catalog.list_rules("E132", kinds=("planning",)) == []
    assert len(rule_catalog.list_rules("E132", kinds=("planning",), active_only=False)) == 1


@pytest.mark.parametrize("qty", ["100.000", "33.333", "0.001", "0.000"])
def test_explain_split_preview_40_60(qty):
    make_e132_veg_oil_split()
    q = Decimal(qty)
    res = rule_catalog.explain_line(norm="E132", hs_code="15132110", description="Vegetable Oil", quantity=q)
    assert [p["item"] for p in res.split_preview] == ["PALM KERNEL OIL", "CHEESE"]
    parts = [p["quantity"] for p in res.split_preview]
    assert all(isinstance(x, Decimal) for x in parts)
    if qty == "100.000":
        assert parts == [Decimal("40.000"), Decimal("60.000")]
    # 3dp rounding may drift by at most 0.001 from the input
    assert abs(sum(parts) - q) <= Decimal("0.001")


def test_explain_cif_split_and_no_qty():
    make_e132_veg_oil_split()
    res = rule_catalog.explain_line(norm="E132", hs_code="15132110", cif=Decimal("550.00"))
    assert [p["cif"] for p in res.split_preview] == [Decimal("220.000"), Decimal("330.000")]
    assert all(p["quantity"] is None for p in res.split_preview)


def test_explain_non_matching_line_has_no_split():
    make_e132_veg_oil_split()
    res = rule_catalog.explain_line(norm="E132", hs_code="99999999", description="Widgets", quantity=Decimal("10"))
    assert res.planning == [] and res.split_preview == []


def test_explain_is_read_only():
    make_e132_veg_oil_split()
    before = (SionPlanningRule.objects.count(), SionPlanningPercentageRow.objects.count(),
              PivotCategoryRule.objects.count())
    with CaptureQueriesContext(connection) as ctx:
        rule_catalog.explain_line(norm="E132", hs_code="15132110", description="Vegetable Oil", quantity=Decimal("1"))
        rule_catalog.list_rules("E132")
    assert not [q for q in ctx.captured_queries if q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))]
    assert before == (SionPlanningRule.objects.count(), SionPlanningPercentageRow.objects.count(),
                      PivotCategoryRule.objects.count())


def test_explain_unmatched_pivot_is_none():
    res = rule_catalog.explain_line(norm="ZZ9", hs_code="0", description="nothing")
    assert res.pivot is None


def test_explain_priority_guard_flags_split_shadowed_by_plain_rule():
    rule = make_e132_veg_oil_split()
    plain = SionPlanningRule.objects.create(
        sion=rule.sion, name="plain", expression=rule.expression, max_unit_price=Decimal("1"),
        unit=rule.unit, priority=rule.priority - 1, rule_type="PERCENTAGE_CAP")
    res = rule_catalog.explain_line(norm="E132", hs_code="15132110", description="Vegetable Oil",
                                    quantity=Decimal("10"))
    by_id = {p["id"]: p for p in res.planning}
    assert by_id[plain.pk]["role"] == "WINNER" and not by_id[plain.pk]["conflict"]
    assert by_id[rule.pk]["role"] == "SHADOWED" and by_id[rule.pk]["conflict"]
