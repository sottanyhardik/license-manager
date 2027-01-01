"""Regression: an untargeted allotment must show in the Item Pivot cell even when a BOE is already mapped to it.

Live case (E132 licence 3411008158): the cell had a mapped BOE, so the whole-source fallback was skipped and the
untargeted allotment vanished (pivot 0, plan dataset 3382). Split cells never had the fallback at all.
"""
from decimal import Decimal as D

import pytest

from apps.allotment.models import AllotmentItems
from apps.core.models import ItemNameModel
from apps.license.models import LicenseItemPlan
from apps.license.services.sion.plan_views import status_with_unlinked
from apps.license.tests.test_pivot_def012_017 import World, _rows

pytestmark = pytest.mark.django_db


def _cell_and_dataset(with_mapped_boe):
    w = World()
    lic, (it,) = w.licence(((100, 500),))
    name = ItemNameModel.objects.get_or_create(name="PA")[0]
    plan = LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=name, planned_quantity=D("30"),
                                          unit_price=D("1"), planned_cif_fc=D("100"))
    if with_mapped_boe:
        row = w.boe_row(it, "10", "10")
        row.bill_of_entry.planning_target_item = name
        row.bill_of_entry.save(update_fields=["planning_target_item"])
    al = w.allotment(it, "9", "9")  # untargeted
    AllotmentItems.objects.filter(pk=al.pk).update(allocation_basis="ACTUAL", search_mode="ACTUAL")
    dataset = status_with_unlinked([plan])[plan.pk]["used_quantity"]
    (cell,) = _rows(w.pivot())[lic.license_number]["items"].values()
    return dataset, D(cell["allotted_qty"])


@pytest.mark.parametrize("with_mapped_boe", [False, True])
def test_untargeted_allotment_is_in_the_pivot_cell(with_mapped_boe):
    dataset, pivot = _cell_and_dataset(with_mapped_boe)
    assert dataset == pivot == D("9")


def test_untargeted_allotment_is_in_split_cells():
    w = World()
    lic, (it,) = w.licence(((100, 500),))
    a, b = (ItemNameModel.objects.get_or_create(name=n)[0] for n in ("PA", "PB"))
    prov = {"strategy": "SPLIT_BY_PERCENT"}
    plans = [LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=n, planned_quantity=D(q), unit_price=D("1"),
                                            planned_cif_fc=D(c), allocation_provenance=prov)
             for n, q, c in ((a, "30", "100"), (b, "60", "200"))]
    al = w.allotment(it, "9", "9")
    AllotmentItems.objects.filter(pk=al.pk).update(allocation_basis="ACTUAL", search_mode="ACTUAL")
    st = status_with_unlinked(plans)
    cells = _rows(w.pivot())[lic.license_number]["items"].values()
    assert sum(D(c["allotted_qty"]) for c in cells) == sum(st[p.pk]["used_quantity"] for p in plans) == D("9")
