"""Planning and Item Pivot credit a BOE debit to the same split member (one rule: effective_target_id)."""
from decimal import Decimal as D

import pytest

from apps.core.models import ItemNameModel
from apps.license.models import LicenseItemPlan
from apps.license.services.planning_usage_reconciliation import aggregate_license_usage
from apps.license.tests.test_pivot_def012_017 import World, _rows

pytestmark = pytest.mark.django_db


def _split_world(status):
    w = World()
    lic, (it,) = w.licence(((100, 500),))
    a, b = (ItemNameModel.objects.get_or_create(name=n)[0] for n in ("PA", "PB"))
    prov = {"strategy": "SPLIT_BY_PERCENT"}
    for name, qty, cif in ((a, "30", "100"), (b, "60", "200")):
        LicenseItemPlan.objects.create(import_item=it, license=lic, item_name=name, planned_quantity=D(qty),
                                       unit_price=D("1"), planned_cif_fc=D(cif), allocation_provenance=prov)
    row = w.boe_row(it, "10", "10")
    boe = row.bill_of_entry
    boe.planning_target_item, boe.planning_mapping_status = a, status
    boe.save(update_fields=["planning_target_item", "planning_mapping_status"])
    return w, lic, it, a, b


def _planning(lic, it, target):
    bucket = aggregate_license_usage(lic.pk)["mapped"].get((it.pk, target.pk))
    return bucket["boe_used_quantity"] if bucket else D("0")


def _pivot(w, lic):
    return {c["item_name"]: D(c["debited_qty"]) for c in _rows(w.pivot())[lic.license_number]["items"].values()}


@pytest.mark.parametrize("status", ["UNMAPPED_AMBIGUOUS", "MAPPED_EXPLICIT", "MAPPED_DETERMINISTIC"])
def test_persisted_target_is_credited_identically_whatever_the_status(status):
    w, lic, it, a, b = _split_world(status)  # UNMAPPED_AMBIGUOUS = the stale status legacy BOEs carry
    cells = _pivot(w, lic)
    assert _planning(lic, it, a) == cells["PA"] == D("10")
    assert _planning(lic, it, b) == cells["PB"] == D("0")


def test_invalid_persisted_target_is_credited_to_no_split_member_by_either():
    w, lic, it, a, b = _split_world("INVALID_PERSISTED_TARGET")
    cells = _pivot(w, lic)
    assert _planning(lic, it, a) == _planning(lic, it, b) == D("0")
    assert cells["PA"] == cells["PB"] == D("0")
    assert aggregate_license_usage(lic.pk)["unmapped_by_source"][it.pk]["boe_used_quantity"] == D("10")
