"""End to end: Allotment -> Planning -> Item Pivot -> Item Report.

One licence flows through all four modules over real HTTP endpoints. After each
step (allocate, allocate more, delete an allocation) the allotment API, the
Item Pivot cell and the Item Report row must tell the same story, so a change
in one module is proven to propagate to every dependent one.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.core.constants import GE
from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel, PurchaseStatus
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan

pytestmark = pytest.mark.django_db

PIVOT_URL = "/api/reports/item-pivot/"
REPORT_URL = "/api/reports/item-report/"
LICENCE_NUMBER = "E2E-FLOW-0001"
D = Decimal

# Licence fixture numbers: export credit 1000, one import item of 100 units
# (cif_fc 500), planned 60 units / 300 CIF.
CREDIT, QTY, PLAN_QTY, PLAN_CIF = D("1000.00"), D("100.000"), D("60.000"), D("300.00")


@pytest.fixture
def flow():
    company = CompanyModel.objects.create(iec="E2E0000001", name="E2E Flow Co")
    user = get_user_model().objects.create_superuser(username="e2e-flow", email="e2e@example.com", password="x")
    api = APIClient()
    api.force_authenticate(user)

    status, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    licence = LicenseDetailsModel.objects.create(
        license_number=LICENCE_NUMBER, exporter=company, purchase_status=status,
        license_date=date.today() - timedelta(days=1), license_expiry_date=date.today() + timedelta(days=90),
    )
    LicenseExportItemModel.objects.create(license=licence, cif_fc=CREDIT)
    hs_code, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")
    item_name = ItemNameModel.objects.create(name="E2E FLOW ITEM")
    item = LicenseImportItemsModel.objects.create(
        license=licence, serial_number=1, description="E2E flow description", hs_code=hs_code,
        quantity=QTY, available_quantity=QTY, cif_fc=D("500.00"),
    )
    item.items.add(item_name)
    # Planning module: a persisted plan for 60 of the 100 units.
    LicenseItemPlan.objects.create(
        license=licence, import_item=item, item_name=item_name,
        planned_quantity=PLAN_QTY, planned_cif_fc=PLAN_CIF,
    )
    allotment = AllotmentModel.objects.create(
        company=company, item_name="E2E FLOW ITEM", required_quantity=QTY,
        unit_value_per_unit=D("5.000"),
    )
    return {"api": api, "licence": licence, "item": item, "allotment": allotment}


def _allocate(flow, qty, cif):
    response = flow["api"].post(
        f"/api/allotment-actions/{flow['allotment'].id}/allocate-items/",
        {"allocations": [{"item_id": flow["item"].id, "qty": qty, "cif_fc": cif}]}, format="json",
    )
    assert response.status_code == 201, response.data
    return response


def _snapshot(flow):
    """What each of the four modules currently reports for the licence."""
    api, licence = flow["api"], flow["licence"]

    allotment = api.get(f"/api/allotments/{flow['allotment'].id}/").json()

    pivot = api.get(PIVOT_URL, {"min_balance": 0, "license_status": "all"}).json()
    row = next(r for g in pivot["groups"] for r in g["licenses"] if r["license_id"] == licence.id)
    cell = next(iter(row["items"].values()))

    report = api.get(REPORT_URL, {"min_balance": 0}).json()
    rows = [r for r in report["items"] if r["license_number"] == LICENCE_NUMBER]
    assert len(rows) == 1, rows

    return {
        "allotted_qty": D(str(allotment["alloted_quantity"])),
        "allotted_value": D(str(allotment["allotted_value"])),
        "plan_qty": D(cell["plan_qty"]),
        "planned_cif": D(cell["planned_cif"]),
        "pivot_allotted_qty": D(cell["allotted_qty"]),
        "pivot_allotted_cif": D(cell["allotted_cif"]),
        "pivot_balance_qty": D(cell["balance_qty"]),
        "report_available_qty": D(str(rows[0]["available_quantity"])),
        "report_available_value": D(str(rows[0]["available_balance"])),
        "licence_balance": D(str(rows[0]["license_running_balance"])),
    }


def _assert_modules_agree(snap, allotted_qty, allotted_cif):
    # Allotment module is the source of truth ...
    assert snap["allotted_qty"] == allotted_qty
    assert snap["allotted_value"] == allotted_cif
    # ... Item Pivot reflects it ...
    assert snap["pivot_allotted_qty"] == allotted_qty
    assert snap["pivot_allotted_cif"] == allotted_cif
    assert snap["pivot_balance_qty"] == QTY - allotted_qty
    # ... Item Report reflects it (quantity and licence CIF balance) ...
    assert snap["report_available_qty"] == QTY - allotted_qty
    assert snap["licence_balance"] == CREDIT - allotted_cif
    # ... D-A: the item's available CIF never exceeds the licence balance.
    assert snap["report_available_value"] <= snap["licence_balance"]
    # ... and planning is unaffected by allotting (plan is a target, not usage).
    assert snap["plan_qty"] == PLAN_QTY
    assert snap["planned_cif"] == PLAN_CIF


def test_allotment_planning_pivot_report_flow_propagates_every_change(flow):
    # 0. Nothing allotted yet: all modules show the untouched licence.
    _assert_modules_agree(_snapshot(flow), D("0"), D("0"))

    # 1. Allocate 40 units / 200 CIF.
    _allocate(flow, "40", "200")
    _assert_modules_agree(_snapshot(flow), D("40"), D("200"))

    # 2. A second allocation of the same item (20 units / 100 CIF) accumulates on
    #    one row; 60 allotted equals the plan.
    _allocate(flow, "20", "100")
    after_two = _snapshot(flow)
    _assert_modules_agree(after_two, D("60"), D("300"))
    assert after_two["pivot_allotted_qty"] == after_two["plan_qty"]
    row = AllotmentItems.objects.get(allotment=flow["allotment"])
    assert row.qty == D("60")

    # 3. Reversal: delete the allocation; every module returns to the untouched state.
    response = flow["api"].delete(f"/api/allotment-actions/{flow['allotment'].id}/delete-item/{row.id}/")
    assert response.status_code in (200, 204), getattr(response, "data", None)
    _assert_modules_agree(_snapshot(flow), D("0"), D("0"))

    # 4. Re-allocating after a reversal propagates again (no stale balance left behind).
    _allocate(flow, "10", "50")
    _assert_modules_agree(_snapshot(flow), D("10"), D("50"))


def test_plan_views_allotted_matches_pivot_for_untargeted_allotment(flow):
    _allocate(flow, "40", "200")
    s = flow["api"].get("/api/license-item-plans/views/", {"group_by": "licence"}).json()["summary"]
    assert (D(s["allotted_quantity"]), D(s["allotted_cif_fc"])) == (D("40"), D("200"))
    assert (D(s["remaining_quantity"]), D(s["remaining_cif_fc"])) == (PLAN_QTY - 40, PLAN_CIF - 200)
    assert D(s["allotted_quantity"]) == _snapshot(flow)["pivot_allotted_qty"]
