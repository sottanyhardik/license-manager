"""Characterisation of real E132 rules 39/58/69 (stored expressions). 58 and 69 overlap by condition."""
from decimal import Decimal

import pytest

from apps.license.services import sion_rule_engine
from apps.license.services.sion import rule_catalog
from apps.license.tests.e132_real_rules_fixture import make_e132_real_rules

pytestmark = pytest.mark.django_db

CHEESE = ("04069000", "CHEESE 0406")
PKO = ("15132110", "PALM KERNEL OIL 1513")


def hits(hs, desc):
    r39, r58, r69 = make_e132_real_rules()
    ctx = {"hs_code": hs, "description": desc}
    return tuple(sion_rule_engine.evaluate_expression(r.expression, ctx) for r in (r39, r58, r69))


def test_cheese_line_matches_39_only():
    assert hits(*CHEESE) == (True, False, False)


def test_pko_line_matches_69_only():
    assert hits(*PKO) == (False, False, True)


def test_39_is_exclusive_with_58():
    # VEG (0406+1513, no CHEESE) is excluded from 39 in test_58_and_69_overlap_characterisation
    assert hits("04061513", "0406 1513 CHEESE") == (True, False, False)  # 58 excluded by NOT CHEESE


def test_58_and_69_overlap_characterisation():
    # 69 is an OR of NOTs: HSN starts 0406 but description lacks "0406" still satisfies it.
    assert hits("04061513", "VEGETABLE OIL 1513") == (False, True, True)


def test_explain_cheese_and_pko_lines():
    make_e132_real_rules()
    c = rule_catalog.explain_line(norm="E132", hs_code=CHEESE[0], description=CHEESE[1], quantity=Decimal("10"))
    assert [p["name"] for p in c.planning] == ["CHEESE"] and c.split_preview == []
    p = rule_catalog.explain_line(norm="E132", hs_code=PKO[0], description=PKO[1], quantity=Decimal("10"))
    assert [x["name"] for x in p.planning] == ["PALM KERNEL OIL"] and p.split_preview == []


def test_58_p5_shadows_69_p7_single_split():
    make_e132_real_rules()
    res = rule_catalog.explain_line(norm="E132", hs_code="04061513", description="VEGETABLE OIL 1513",
                                    quantity=Decimal("100"), cif=Decimal("500"))
    assert [(x["name"], x["priority"]) for x in res.planning] == [("VEG OIL", 5), ("PALM KERNEL OIL", 7)]
    # only the first (priority 5) split is previewed; 69 adds no second plan
    assert [(s["item"], s["quantity"]) for s in res.split_preview] == [
        ("PALM KERNEL OIL", Decimal("40.000")), ("CHEESE", Decimal("60.000"))]
