"""Allocate and delete each append one ledger row; the row survives the item's hard delete."""
from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.allotment.models import AllotmentItems, AllotmentModel, AuditEvent
from apps.allotment.tests.test_allocate_items_plan_line_balance import (  # noqa: F401  (fixtures)
    allotment_client, allotment_obj, veg_oil_split, _allocate, _set_live_balance,
)

pytestmark = pytest.mark.django_db


def test_release_writes_ledger_row_and_item_delete_is_not_blocked(allotment_client, allotment_obj, veg_oil_split):
    item = AllotmentItems.objects.create(
        allotment=allotment_obj, item=veg_oil_split["import_item"], plan_line=veg_oil_split["pko_line"],
        allocation_basis="PLAN", search_mode="PLAN", qty=Decimal("20.000"), cif_fc=Decimal("36.00"))
    with patch("apps.license.tasks.replan_license_task.run"):
        r = allotment_client.delete(f"/api/allotment-actions/{allotment_obj.id}/delete-item/{item.id}/")
    assert r.status_code == 200, r.data
    (ev,) = AuditEvent.objects.filter(action=AuditEvent.RELEASE)
    assert (ev.quantity_before, ev.quantity_after) == (Decimal("20.000"), Decimal("0.000"))
    assert ev.details["allotment_item_id"] == item.id and ev.allocation_item_id is None


def test_allocate_then_amend_writes_two_ledger_rows(allotment_client, allotment_obj, veg_oil_split):
    item, line = veg_oil_split["import_item"], veg_oil_split["pko_line"]
    item.quantity = item.available_quantity = Decimal("100.000")
    item.save(update_fields=["quantity", "available_quantity"])
    _set_live_balance(veg_oil_split["license"], Decimal("10000.00"))
    line.planned_quantity = line.remaining_quantity = Decimal("100.000")
    line.planned_cif_fc = line.remaining_cif_fc = Decimal("5000.00")
    line.save(update_fields=["planned_quantity", "remaining_quantity", "planned_cif_fc", "remaining_cif_fc"])
    allotment_obj.unit_value_per_unit = Decimal("18.007")
    allotment_obj.save(update_fields=["unit_value_per_unit"])
    for _ in range(2):
        r = _allocate(allotment_client, allotment_obj, item.id, "10.000", "180.07", plan_line_id=line.id)
        assert r.status_code == 201, r.data
    evs = list(AuditEvent.objects.filter(action=AuditEvent.ALLOCATION).order_by("id"))
    assert [(e.quantity_before, e.quantity_after) for e in evs] == [
        (Decimal("0"), Decimal("10.000")), (Decimal("10.000"), Decimal("20.000"))]


@pytest.mark.django_db(transaction=True)
def test_concurrent_allocations_cannot_exceed_plan(allotment_client, allotment_obj, veg_oil_split):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connection

    item, line = veg_oil_split["import_item"], veg_oil_split["pko_line"]
    item.quantity = item.available_quantity = Decimal("100.000")
    item.save(update_fields=["quantity", "available_quantity"])
    _set_live_balance(veg_oil_split["license"], Decimal("10000.00"))
    line.planned_quantity = line.remaining_quantity = Decimal("100.000")
    line.planned_cif_fc = line.remaining_cif_fc = Decimal("5000.00")
    line.save(update_fields=["planned_quantity", "remaining_quantity", "planned_cif_fc", "remaining_cif_fc"])
    allotment_obj.unit_value_per_unit = Decimal("18.007")
    allotment_obj.save(update_fields=["unit_value_per_unit"])
    # Two allotments, so the unique (allotment, item, plan) constraint cannot be what stops the second one.
    other = AllotmentModel.objects.create(company=allotment_obj.company, required_quantity=Decimal("1000000.00"),
                                          unit_value_per_unit=Decimal("18.007"))
    gate = Barrier(2)

    def go(allotment):
        try:
            gate.wait(timeout=10)
            return _allocate(allotment_client, allotment, item.id, "60.000", "1080.42", plan_line_id=line.id).status_code
        finally:
            connection.close()

    with ThreadPoolExecutor(2) as ex:
        codes = sorted(f.result() for f in [ex.submit(go, allotment_obj), ex.submit(go, other)])
    total = sum(i.qty for i in AllotmentItems.objects.all())
    assert codes[0] == 201 and codes[1] >= 400, codes
    assert total == Decimal("60.000")
    assert AuditEvent.objects.filter(action=AuditEvent.ALLOCATION).count() == 1


def test_allocate_is_capped_by_the_dataset_remaining_including_untargeted_allotments(
        allotment_client, allotment_obj, veg_oil_split):
    """An untargeted 'Actual' allotment is attributed to the plan line (dataset), so a PLAN allocation may only use
    what is left after it - even though the PLAN-only ledger would still show the full line as free."""
    item, line = veg_oil_split["import_item"], veg_oil_split["pko_line"]
    item.quantity = item.available_quantity = Decimal("1000.000")  # stock is not the limit here; the plan is
    item.save(update_fields=["quantity", "available_quantity"])
    _set_live_balance(veg_oil_split["license"], Decimal("100000.00"))
    line.planned_quantity = line.remaining_quantity = Decimal("100.000")
    line.planned_cif_fc = line.remaining_cif_fc = Decimal("5000.00")
    line.save(update_fields=["planned_quantity", "remaining_quantity", "planned_cif_fc", "remaining_cif_fc"])
    allotment_obj.unit_value_per_unit = Decimal("18.007")
    allotment_obj.save(update_fields=["unit_value_per_unit"])
    other = AllotmentModel.objects.create(company=allotment_obj.company, required_quantity=Decimal("1000"),
                                          unit_value_per_unit=Decimal("18.007"), planning_target_item=line.item_name)
    AllotmentItems.objects.create(allotment=other, item=item, allocation_basis="ACTUAL", search_mode="ACTUAL",
                                  qty=Decimal("70.000"), cif_fc=Decimal("1260.49"))
    ok = _allocate(allotment_client, allotment_obj, item.id, "30.000", "540.21", plan_line_id=line.id)
    assert ok.status_code == 201, ok.data
    over = _allocate(allotment_client, allotment_obj, item.id, "1.000", "18.01", plan_line_id=line.id)
    code = over.data["errors"][0]["code"]
    assert over.status_code == 400 and "PLAN" in code, over.data
