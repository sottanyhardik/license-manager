"""Item Pivot vs the import-item dataset's allotted attribution (status_with_unlinked).

The pivot merges a product's plan lines into one cell, so only the TOTAL allotted per licence item can be compared.
Agreement: untargeted allotment (D1) and allotment targeted at a planned item. Known divergence (OD-8, pinned, not
fixed): an allotment targeted at an UNPLANNED item is 'not attributed' in the dataset (D2) while the pivot still shows
it through its whole-source fallback.
"""
from decimal import Decimal as D

import pytest

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.core.models import ItemNameModel
from apps.license.models import LicenseItemPlan
from apps.license.services.sion.plan_views import status_with_unlinked
from apps.license.tests.test_pivot_def012_017 import World, _rows

pytestmark = pytest.mark.django_db


def _totals(target):
    w = World()
    lic, (it,) = w.licence(((100, 500),))
    a, b, c = (ItemNameModel.objects.get_or_create(name=n)[0] for n in ("PA", "PB", "PC"))
    plans = [LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=n, planned_quantity=D(q),
                                            unit_price=D("1"), planned_cif_fc=D(cif))
             for n, q, cif in ((a, "30", "100"), (b, "60", "200"))]
    al = AllotmentModel.objects.create(company=w.company, item_name="X", required_quantity=D("9"), unit_value_per_unit=D("1"),
                                       planning_target_item={"A": a, "B": b, "C": c, None: None}[target])
    AllotmentItems.objects.create(allotment=al, item=it, allocation_basis="ACTUAL", search_mode="ACTUAL",
                                  qty=D("9"), cif_fc=D("9"), cif_inr=D("9"))
    st = status_with_unlinked(plans)
    dataset = sum(st[p.pk]["used_quantity"] for p in plans)
    (cell,) = _rows(w.pivot())[lic.license_number]["items"].values()
    return dataset, D(cell["allotted_qty"])


@pytest.mark.parametrize("target", [None, "A", "B"])
def test_pivot_and_dataset_agree_on_total_allotted(target):
    dataset, pivot = _totals(target)
    assert dataset == pivot == D("9")


def test_unplanned_target_diverges_known_od8():
    dataset, pivot = _totals("C")
    assert (dataset, pivot) == (D("0"), D("9"))  # dataset: D2 not attributed; pivot: whole-source fallback (OD-8)


def test_untargeted_allotment_is_split_by_planned_cif_in_the_dataset():
    w = World()
    lic, (it,) = w.licence(((100, 500),))
    a, b = (ItemNameModel.objects.get_or_create(name=n)[0] for n in ("PA", "PB"))
    pa = LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=a, planned_quantity=D("30"), unit_price=D("1"), planned_cif_fc=D("100"))
    pb = LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=b, planned_quantity=D("60"), unit_price=D("1"), planned_cif_fc=D("200"))
    al = AllotmentModel.objects.create(company=w.company, item_name="X", required_quantity=D("9"), unit_value_per_unit=D("1"))
    AllotmentItems.objects.create(allotment=al, item=it, allocation_basis="ACTUAL", search_mode="ACTUAL", qty=D("9"), cif_fc=D("9"), cif_inr=D("9"))
    st = status_with_unlinked([pa, pb])
    assert (st[pa.pk]["used_quantity"], st[pb.pk]["used_quantity"]) == (D("3.000"), D("6.000"))
