"""Integration coverage for the sole supported manual-plan mutation contract.

Individual plan-line POST/PATCH endpoints are deliberately read-only: accepting
them would create a second persistence authority beside ``bulk-upsert`` and the
canonical planner. These tests exercise quantity/CIF validation, replacement,
authorization, and deletion through the supported API instead.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.core.models import CompanyModel, ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan

User = get_user_model()
PLANS_URL = "/api/license-item-plans/"
BULK_URL = f"{PLANS_URL}bulk-upsert/"


@pytest.fixture
def planned_license(db):
    company = CompanyModel.objects.create(iec="6234567890", name="Plan API Exporter")
    license_obj = LicenseDetailsModel.objects.create(
        license_number="PLAN-API-001", license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=30), exporter=company,
    )
    LicenseExportItemModel.objects.create(license=license_obj, cif_fc=Decimal("1000.00"))
    item = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=1, description="Plan API Item",
        quantity=Decimal("100.000"), available_quantity=Decimal("100.000"),
    )
    return license_obj, item


@pytest.fixture
def license_manager_client(db, planned_license):
    license_obj, _ = planned_license
    user = User.objects.create_user(
        username="item-plan-api-manager", email="item-plan-api-manager@example.com",
        password="RoleP@ssw0rd123",
    )
    group, _ = Group.objects.get_or_create(name="LICENSE_MANAGER")
    user.groups.add(group)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return client


def _bulk(client, license_obj, *lines):
    return client.post(BULK_URL, {"license": license_obj.id, "lines": [
        {
            "import_item": item.id, "item_name": None, "planned_quantity": str(qty),
            "unit_price": str(price), "planned_cif_fc": str(cif), "note": "",
        }
        for item, qty, price, cif in lines
    ]}, format="json")


@pytest.mark.django_db
def test_direct_line_writes_are_prohibited_to_preserve_one_authority(license_manager_client, planned_license):
    _, item = planned_license
    response = license_manager_client.post(PLANS_URL, {
        "import_item": item.id, "planned_quantity": "1.000", "unit_price": "1.00",
        "planned_cif_fc": "1.00",
    }, format="json")
    assert response.status_code == 403


@pytest.mark.django_db
def test_bulk_exact_capacity_and_cif_persists_canonical_pair(license_manager_client, planned_license):
    license_obj, item = planned_license
    response = _bulk(license_manager_client, license_obj, (item, "100.000", "10.00", "999.99"))
    assert response.status_code == 200, response.data
    row = LicenseItemPlan.objects.get(license=license_obj)
    assert row.planned_quantity == Decimal("100.000")
    # The canonical service derives CIF from qty × price; caller-supplied CIF is not trusted.
    assert row.planned_cif_fc == Decimal("1000.00")


@pytest.mark.django_db
def test_bulk_upsert_accepts_the_item_pivot_manual_plan_payload(license_manager_client, planned_license):
    """Regression for the manual Item Pivot save payload shape.

    ``planned_cif_fc`` is display data; the canonical writer derives the
    persisted amount from quantity × unit price, while retaining the supplied
    valid item-name label.
    """
    license_obj, item = planned_license
    item.quantity = Decimal("6122.740")
    item.available_quantity = Decimal("6122.000")
    item.save(update_fields=["quantity", "available_quantity"])
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal("24961.44"))
    item_name = ItemNameModel.objects.create(name="Other confectionery ingredients")

    response = license_manager_client.post(BULK_URL, {
        "license": license_obj.id,
        "lines": [{
            "import_item": item.id,
            "item_name": item_name.id,
            "planned_quantity": 6122,
            "unit_price": 2.7,
            "planned_cif_fc": 16529.4,
            "note": "",
        }],
    }, format="json")

    assert response.status_code == 200, response.data
    row = LicenseItemPlan.objects.get(license=license_obj)
    assert row.item_name_id == item_name.id
    assert row.planned_quantity == Decimal("6122.000")
    assert row.unit_price == Decimal("2.70")
    assert row.planned_cif_fc == Decimal("16529.40")


@pytest.mark.django_db
def test_bulk_upsert_returns_structured_400_for_unknown_item_name(license_manager_client, planned_license):
    license_obj, item = planned_license

    response = license_manager_client.post(BULK_URL, {
        "license": license_obj.id,
        "lines": [{
            "import_item": item.id,
            "item_name": 999999999,
            "planned_quantity": 1,
            "unit_price": 1,
            "planned_cif_fc": 1,
            "note": "",
        }],
    }, format="json")

    assert response.status_code == 400
    assert response.data["code"] == "INVALID_INPUT"
    assert response.data["details"]["item_name_ids"] == [999999999]
    assert not LicenseItemPlan.objects.filter(license=license_obj).exists()


@pytest.mark.django_db
def test_bulk_replace_removes_used_split_projections_without_losing_durable_allotment_identity(
    license_manager_client, planned_license,
):
    """A re-plan replaces projections while PLAN debits retain their target facts."""
    license_obj, item = planned_license
    first_name = ItemNameModel.objects.create(name="Historical split one")
    second_name = ItemNameModel.objects.create(name="Historical split two")
    first_plan = LicenseItemPlan.objects.create(
        license=license_obj, import_item=item, item_name=first_name,
        planned_quantity=Decimal("40.000"), unit_price=Decimal("1.00"),
        planned_cif_fc=Decimal("40.00"),
    )
    second_plan = LicenseItemPlan.objects.create(
        license=license_obj, import_item=item, item_name=second_name,
        planned_quantity=Decimal("60.000"), unit_price=Decimal("1.00"),
        planned_cif_fc=Decimal("60.00"),
    )
    allotment = AllotmentModel.objects.create(
        company=license_obj.exporter, required_quantity=Decimal("100.000"),
    )
    first_debit = AllotmentItems.objects.create(
        allotment=allotment, item=item, plan_line=first_plan,
        planning_target_item=first_name,
        allocation_basis="PLAN", search_mode="PLAN", qty=Decimal("10.000"), cif_fc=Decimal("10.00"),
    )
    second_debit = AllotmentItems.objects.create(
        allotment=allotment, item=item, plan_line=second_plan,
        planning_target_item=second_name,
        allocation_basis="PLAN", search_mode="PLAN", qty=Decimal("20.000"), cif_fc=Decimal("20.00"),
    )

    response = _bulk(license_manager_client, license_obj, (item, "10.000", "1.00", "10.00"))

    assert response.status_code == 200, response.data
    first_debit.refresh_from_db()
    second_debit.refresh_from_db()
    assert not LicenseItemPlan.objects.filter(pk__in=[first_plan.pk, second_plan.pk]).exists()
    assert first_debit.plan_line_id is None
    assert second_debit.plan_line_id is None
    assert first_debit.planning_target_item_id == first_name.id
    assert second_debit.planning_target_item_id == second_name.id
    active_plans = LicenseItemPlan.objects.filter(license=license_obj, is_active=True)
    assert active_plans.count() == 1
    assert active_plans.get().planned_quantity == Decimal("10.000")

    list_response = license_manager_client.get(PLANS_URL, {"license": license_obj.id})
    listed = list_response.data.get("results", list_response.data)
    assert list_response.status_code == 200
    assert [row["id"] for row in listed] == [active_plans.get().id]


@pytest.mark.django_db
def test_delete_used_plan_supersedes_instead_of_nulling_allotment_identity(
    license_manager_client, planned_license,
):
    license_obj, item = planned_license
    plan = LicenseItemPlan.objects.create(
        license=license_obj,
        import_item=item,
        planned_quantity=Decimal("10.000"),
        unit_price=Decimal("1.00"),
        planned_cif_fc=Decimal("10.00"),
    )
    allotment = AllotmentModel.objects.create(
        company=license_obj.exporter, required_quantity=Decimal("10.000"),
    )
    debit = AllotmentItems.objects.create(
        allotment=allotment, item=item, plan_line=plan,
        allocation_basis="PLAN", search_mode="PLAN", qty=Decimal("1.000"), cif_fc=Decimal("1.00"),
    )

    response = license_manager_client.delete(f"{PLANS_URL}{plan.pk}/")

    assert response.status_code == 204
    plan.refresh_from_db()
    debit.refresh_from_db()
    assert not plan.is_active
    assert debit.plan_line_id == plan.id
    assert license_manager_client.get(f"{PLANS_URL}{plan.pk}/").status_code == 404


@pytest.mark.django_db
def test_bulk_over_capacity_returns_persisted_valid_portion_and_shortage(license_manager_client, planned_license):
    license_obj, item = planned_license
    response = _bulk(license_manager_client, license_obj, (item, "100.001", "1.00", "100.01"))
    assert response.status_code == 200, response.data
    (line,) = response.data["lines"]
    assert Decimal(str(line["planned_quantity"])) == Decimal("100.000")
    assert Decimal(str(line["capped_qty"])) == Decimal("0.001")
    assert line["was_quantity_capped"] is True


@pytest.mark.django_db
def test_bulk_cif_pool_reduces_effective_rate_without_overspending(license_manager_client, planned_license):
    license_obj, item = planned_license
    response = _bulk(license_manager_client, license_obj, (item, "100.000", "20.00", "2000.00"))
    assert response.status_code == 200, response.data
    row = LicenseItemPlan.objects.get(license=license_obj)
    assert row.planned_quantity == Decimal("100.000")
    assert row.planned_cif_fc <= Decimal("1000.00")
    assert row.planned_cif_fc == row.planned_quantity * row.unit_price


@pytest.mark.django_db
def test_bulk_replace_does_not_double_count_old_lines(license_manager_client, planned_license):
    license_obj, item = planned_license
    assert _bulk(license_manager_client, license_obj, (item, "100.000", "10.00", "1000.00")).status_code == 200
    response = _bulk(license_manager_client, license_obj, (item, "10.000", "10.00", "100.00"))
    assert response.status_code == 200, response.data
    assert list(LicenseItemPlan.objects.filter(license=license_obj).values_list(
        "planned_quantity", "planned_cif_fc",
    )) == [(Decimal("10.000"), Decimal("100.00"))]


@pytest.mark.django_db
def test_delete_frees_plan_and_next_bulk_save_recreates_it(license_manager_client, planned_license):
    license_obj, item = planned_license
    assert _bulk(license_manager_client, license_obj, (item, "100.000", "10.00", "1000.00")).status_code == 200
    row = LicenseItemPlan.objects.get(license=license_obj)
    assert license_manager_client.delete(f"{PLANS_URL}{row.pk}/").status_code == 204
    assert not LicenseItemPlan.objects.filter(license=license_obj).exists()
    assert _bulk(license_manager_client, license_obj, (item, "100.000", "10.00", "1000.00")).status_code == 200


@pytest.mark.django_db
def test_zero_balance_cannot_create_positive_cif_plan(license_manager_client, planned_license):
    license_obj, item = planned_license
    LicenseExportItemModel.objects.filter(license=license_obj).delete()
    response = _bulk(license_manager_client, license_obj, (item, "1.000", "10.00", "10.00"))
    assert response.status_code == 200, response.data
    row = LicenseItemPlan.objects.get(license=license_obj)
    assert row.planned_cif_fc == Decimal("0.00")


def _priced_line(item, quantity, price, **fields):
    return {"import_item": item.pk, "planned_quantity": quantity, "requested_unit_price": price, **fields}


def _price_request(client, license_obj, item, *lines, preview=False):
    url = f"{PLANS_URL}price-preview/" if preview else BULK_URL
    return client.post(url, {
        "license": license_obj.pk, "planning_group": item.pk, "lines": list(lines),
    }, format="json")


@pytest.mark.parametrize("requested,credit,effective", [
    ("5.00", "450.00", "4.50"),
    ("4.00", "450.00", "4.00"),
    ("5.00", "550.00", "5.00"),
])
def test_manual_effective_price_preview_and_save(
    license_manager_client, planned_license, requested, credit, effective,
):
    license_obj, item = planned_license
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal(credit))
    line = _priced_line(item, "100", requested)
    preview = _price_request(license_manager_client, license_obj, item, line, preview=True)
    assert preview.status_code == 200, preview.data
    assert preview.data["lines"][0]["unit_price"] == Decimal(effective)
    assert not LicenseItemPlan.objects.filter(license=license_obj).exists()
    saved = _price_request(license_manager_client, license_obj, item, line)
    assert saved.status_code == 200, saved.data
    plan = LicenseItemPlan.objects.get(license=license_obj)
    assert plan.unit_price == Decimal(effective)
    assert plan.planned_cif_fc == 100 * Decimal(effective)
    row = license_manager_client.get(PLANS_URL, {"license": license_obj.pk}).json()["results"][0]
    assert row["requested_unit_price"] == requested
    assert row["effective_unit_price"] == effective
    detail = license_manager_client.get(f"/api/licenses/{license_obj.pk}/")
    assert detail.status_code == 200, detail.data
    planning = detail.data["operational_reconciliation"]
    assert Decimal(planning["remaining_planning_cif"]) == Decimal(credit) - plan.planned_cif_fc


@pytest.mark.parametrize("credit", ["0", "-1"])
def test_exhausted_cif_blocks_manual_planning(license_manager_client, planned_license, credit):
    license_obj, item = planned_license
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal(credit))
    response = _price_request(license_manager_client, license_obj, item, _priced_line(item, "10", "5"))
    assert response.status_code == 400, response.data
    assert "No available licence CIF" in response.data["message"]
    assert not LicenseItemPlan.objects.filter(license=license_obj).exists()


def test_manual_lines_share_one_pool_and_recover_after_deletion(license_manager_client, planned_license):
    license_obj, item = planned_license
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal("450"))
    olive = ItemNameModel.objects.create(name="Olive Oil")
    lines = [_priced_line(item, "50", rate, item_name=olive.pk) for rate in ("4", "6")]
    response = _price_request(license_manager_client, license_obj, item, *lines)
    assert response.status_code == 200, response.data
    first, second = LicenseItemPlan.objects.filter(license=license_obj).order_by("pk")
    assert (first.unit_price, second.unit_price) == (Decimal("4.00"), Decimal("5.00"))
    assert first.planned_cif_fc + second.planned_cif_fc == Decimal("450")
    response = license_manager_client.delete(f"{PLANS_URL}{first.pk}/")
    assert response.status_code == 204
    second = license_manager_client.get(PLANS_URL, {"license": license_obj.pk}).json()["results"][0]
    assert second["effective_unit_price"] == "6.00"
    assert second["effective_planned_cif"] == "300.00"


def test_manual_price_tracks_boe_and_reversal(license_manager_client, planned_license):
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    from apps.core.constants import DEBIT

    license_obj, item = planned_license
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal("500"))
    response = _price_request(license_manager_client, license_obj, item, _priced_line(item, "100", "5"))
    assert response.status_code == 200, response.data

    def effective():
        return license_manager_client.get(PLANS_URL, {"license": license_obj.pk}).json()["results"][0]

    boe = BillOfEntryModel.objects.create(
        company=license_obj.exporter, bill_of_entry_number="BOE-PLAN-PRICE", bill_of_entry_date=date.today(),
        exchange_rate=Decimal("80"), product_name="Olive Oil",
    )
    row = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=item, transaction_type=DEBIT, qty=Decimal("10"),
        cif_fc=Decimal("50"), cif_inr=Decimal("4000"),
    )
    assert effective()["effective_unit_price"] == "4.50"
    assert effective()["effective_planned_cif"] == "450.00"
    row.refresh_from_db()
    assert row.cif_fc == Decimal("50.00")
    row.delete()
    assert effective()["effective_unit_price"] == "5.00"
    assert effective()["effective_planned_cif"] == "500.00"


def test_manual_price_tracks_allotment_and_credit_without_rewriting_them(license_manager_client, planned_license):
    license_obj, item = planned_license
    credit = license_obj.export_license.get()
    credit.cif_fc = Decimal("500")
    credit.save(update_fields=["cif_fc"])
    response = _price_request(license_manager_client, license_obj, item, _priced_line(item, "100", "5"))
    assert response.status_code == 200, response.data
    allotment = AllotmentModel.objects.create(company=license_obj.exporter, item_name="Olive Oil")
    debit = AllotmentItems.objects.create(
        allotment=allotment, item=item, qty=Decimal("10"), cif_fc=Decimal("50"), cif_inr=Decimal("4000"),
    )

    def effective():
        return license_manager_client.get(PLANS_URL, {"license": license_obj.pk}).json()["results"][0]["effective_unit_price"]

    assert effective() == "4.50"
    credit.cif_fc = Decimal("525")
    credit.save(update_fields=["cif_fc"])
    assert effective() == "4.75"
    debit.refresh_from_db()
    assert debit.cif_fc == Decimal("50")


def test_manual_quantity_edit_reprices_existing_line(license_manager_client, planned_license):
    license_obj, item = planned_license
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal("450"))
    assert _price_request(license_manager_client, license_obj, item, _priced_line(item, "100", "5")).status_code == 200
    plan = LicenseItemPlan.objects.get(license=license_obj)
    response = _price_request(license_manager_client, license_obj, item, _priced_line(item, "90", "5", id=plan.pk))
    assert response.status_code == 200, response.data
    plan.refresh_from_db()
    assert (plan.planned_quantity, plan.unit_price, plan.planned_cif_fc) == (
        Decimal("90.000"), Decimal("5.00"), Decimal("450.00"),
    )


@pytest.mark.parametrize("debit_before_plan", [True, False])
def test_mapped_boe_only_releases_its_post_plan_reservation(license_manager_client, planned_license, debit_before_plan):
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    from apps.core.constants import DEBIT

    license_obj, item = planned_license
    olive = ItemNameModel.objects.create(name="Olive Oil")
    other = LicenseImportItemsModel.objects.create(
        license=license_obj, serial_number=2, description="Other planning item", quantity=Decimal("20"),
    )
    LicenseExportItemModel.objects.filter(license=license_obj).update(cif_fc=Decimal("500" if debit_before_plan else "550"))

    def debit():
        boe = BillOfEntryModel.objects.create(
            company=license_obj.exporter, bill_of_entry_number="BOE-ATTRIBUTED-PRICE", bill_of_entry_date=date.today(),
            exchange_rate=Decimal("80"), product_name="Olive Oil",
        )
        RowDetails.objects.create(
            bill_of_entry=boe, sr_number=item, transaction_type=DEBIT, qty=Decimal("10"),
            cif_fc=Decimal("50"), cif_inr=Decimal("4000"),
        )
        BillOfEntryModel.objects.filter(pk=boe.pk).update(
            planning_target_item=olive, planning_mapping_status="MAPPED_EXPLICIT",
        )
        item.refresh_from_db()

    if debit_before_plan:
        debit()
    first = _priced_line(item, "90" if debit_before_plan else "100", "5", item_name=olive.pk)
    response = _price_request(license_manager_client, license_obj, item, first)
    assert response.status_code == 200, response.data
    if not debit_before_plan:
        debit()
    response = _price_request(license_manager_client, license_obj, other, _priced_line(other, "10", "5"))
    assert response.status_code == (400 if debit_before_plan else 200), response.data
    if not debit_before_plan:
        assert response.data["lines"][0]["unit_price"] == Decimal("5.00")
