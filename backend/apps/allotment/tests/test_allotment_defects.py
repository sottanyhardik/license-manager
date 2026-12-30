"""Regression tests for allotment defects found in the module audit."""
from decimal import Decimal

import pytest

from apps.allotment.models import AllotmentItems
from apps.allotment.tests.test_allotment_query_budgets import api, company, make_allotment, make_item  # noqa: F401

pytestmark = pytest.mark.django_db


def _allocate(api, allotment, item, qty="1", cif="10.00", **extra):
    return api.post(
        f"/api/allotment-actions/{allotment.id}/allocate-items/",
        {"allocations": [{"item_id": item.id, "qty": qty, "cif_fc": cif, **extra}]}, format="json",
    )


def test_allocate_response_reports_post_write_totals(api, company):
    allotment = make_allotment(company, 1)  # 1.000 qty / 10.00 already allotted
    response = _allocate(api, allotment, make_item(company), qty="5", cif="50.00")
    assert response.status_code == 201, response.data
    body = response.data["allotment"]
    assert Decimal(body["alloted_quantity"]) == Decimal("6.00")
    assert Decimal(body["allotted_value"]) == Decimal("60.00")
    assert Decimal(body["balanced_quantity"]) == Decimal("99994.00")
    assert len(body["allotment_details"]) == 2


def test_allocate_unknown_allotment_is_404_not_500(api):
    response = api.post("/api/allotment-actions/987654/allocate-items/", {"allocations": []}, format="json")
    assert response.status_code == 404


def test_allocation_derives_cif_inr_from_exchange_rate(api, company):
    allotment = make_allotment(company, 0)
    allotment.exchange_rate = Decimal("84.500000")
    allotment.save()
    response = _allocate(api, allotment, make_item(company), qty="3", cif="30.00")
    assert response.status_code == 201, response.data
    row = AllotmentItems.objects.get(allotment=allotment)
    assert row.cif_inr == Decimal("2535.00")  # 30.00 * 84.5


def test_failed_delete_item_rolls_back(api, company, monkeypatch):
    allotment = make_allotment(company, 1)
    row = allotment.allotment_details.get()

    def boom(_item):
        raise RuntimeError("balance refresh failed")
    monkeypatch.setattr("apps.core.scripts.calculate_balance.update_balance_values", boom)
    response = api.delete(f"/api/allotment-actions/{allotment.id}/delete-item/{row.id}/")
    assert response.status_code == 400
    assert AllotmentItems.objects.filter(pk=row.pk).exists()


def test_edit_cannot_shrink_requirement_below_allotted(api, company):
    allotment = make_allotment(company, 3)  # 3.000 allotted
    response = api.patch(f"/api/allotments/{allotment.id}/", {"required_quantity": "2.00"}, format="json")
    assert response.status_code == 400, response.data
    allotment.refresh_from_db()
    assert allotment.required_quantity == Decimal("100000.00")
    ok = api.patch(f"/api/allotments/{allotment.id}/", {"required_quantity": "3.00"}, format="json")
    assert ok.status_code == 200, ok.data


def test_unchanged_required_quantity_stays_editable_when_over_allotted(api, company):
    """A legacy over-allotted record must still accept other edits (form PUTs the whole payload)."""
    allotment = make_allotment(company, 3)
    type(allotment).objects.filter(pk=allotment.pk).update(required_quantity=Decimal("2.00"))
    response = api.patch(
        f"/api/allotments/{allotment.id}/",
        {"required_quantity": "2.00", "contact_person": "X"},
        format="json",
    )
    assert response.status_code == 200, response.data


def test_pair_tolerance_is_one_cent(api, company):
    """Documents the deliberate +/-0.01 tolerance (commit d89d9d91)."""
    allotment = make_allotment(company, 0)
    assert _allocate(api, allotment, make_item(company), qty="10", cif="99.99").status_code == 201
    bad = _allocate(api, allotment, make_item(company), qty="10", cif="99.98")
    assert bad.status_code == 400 and bad.data["errors"][0]["code"] == "ALLOCATION_PAIR_MISMATCH"


def test_multi_row_request_cannot_exceed_requirement(api, company):
    allotment = make_allotment(company, 0)
    allotment.required_quantity = Decimal("10.00")
    allotment.save()
    first, second = make_item(company), make_item(company)
    response = api.post(f"/api/allotment-actions/{allotment.id}/allocate-items/", {"allocations": [
        {"item_id": first.id, "qty": "10", "cif_fc": "100.00"},
        {"item_id": second.id, "qty": "10", "cif_fc": "100.00"},
    ]}, format="json")
    assert response.status_code == 400
    assert not AllotmentItems.objects.filter(allotment=allotment).exists()  # all-or-nothing


def test_search_box_finds_allotment_by_licence_number(api, company):
    allotment = make_allotment(company, 1)
    number = allotment.allotment_details.get().item.license.license_number
    found = api.get("/api/allotments/", {"search": number}).data
    ids = [r["id"] for r in (found["results"] if isinstance(found, dict) else found)]
    assert allotment.id in ids
    miss = api.get("/api/allotments/", {"search": "NO-SUCH-LICENCE"}).data
    assert not (miss["results"] if isinstance(miss, dict) else miss)


def test_delete_blocked_when_linked_to_a_bill_of_entry(api, company):
    from apps.bill_of_entry.models import BillOfEntryModel
    from apps.core.models import PortModel
    from apps.allotment.models import AllotmentModel

    allotment = make_allotment(company, 0)
    port = PortModel.objects.create(name="Del Port", code="DLP1")
    boe = BillOfEntryModel.objects.create(company=company, port=port, bill_of_entry_number="BOE-DEL-1")
    boe.allotment.add(allotment)
    response = api.delete(f"/api/allotments/{allotment.id}/")
    assert response.status_code == 400
    assert AllotmentModel.objects.filter(pk=allotment.pk).exists()
    boe.allotment.clear()
    assert api.delete(f"/api/allotments/{allotment.id}/").status_code == 204
