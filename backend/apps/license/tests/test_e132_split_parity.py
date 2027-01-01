"""Rule-58-style DB split (planning rule rows) vs the hard-coded e132_plan 40/60."""
from decimal import Decimal

import pytest

from apps.license.tests.legacy import e132_plan
from apps.license.services.sion import rule_catalog
from apps.license.tests.sion_fixtures import make_e132_veg_oil_split

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("qty", ["100.000", "1250.500", "0.001", "7.777"])
def test_db_split_matches_hardcoded_split(qty):
    q = Decimal(qty)
    make_e132_veg_oil_split()
    hard = e132_plan._split_veg_oil_record(q)
    preview = {p["item"]: p["quantity"] for p in
               rule_catalog.explain_line(norm="E132", hs_code="15132110",
                                         description="Vegetable Oil", quantity=q).split_preview}
    assert set(hard) == {e132_plan.PKO, e132_plan.CHEESE}
    # preview is quantised to 3dp, the legacy helper is exact: compare within half a milli-unit
    assert abs(preview["PALM KERNEL OIL"] - hard[e132_plan.PKO]) <= Decimal("0.0005")
    assert abs(preview["CHEESE"] - hard[e132_plan.CHEESE]) <= Decimal("0.0005")


def test_legacy_split_exact_and_zero():
    assert e132_plan._split_veg_oil_record(Decimal("100")) == {e132_plan.PKO: Decimal("40.0"), e132_plan.CHEESE: Decimal("60.0")}
    assert all(v == 0 for v in e132_plan._split_veg_oil_record(Decimal("-5")).values())


def test_invalid_percent_total_reports_not_raises():
    make_e132_veg_oil_split(pko_pct="30", cheese_pct="60")  # pool shortfall: 90%
    res = rule_catalog.explain_line(norm="E132", hs_code="15132110", description="Vegetable Oil",
                                    quantity=Decimal("100"))
    assert sum(p["quantity"] for p in res.split_preview) == Decimal("90.000")
