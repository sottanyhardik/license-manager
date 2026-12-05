from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework.test import APIClient

from apps.allotment.models import AllotmentItems, AllotmentModel
from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
from apps.core.models import CompanyModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import (
    AllocationDetail, LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan,
)
from apps.license.services.allocation_boe_utilisation import bind_row_details_to_committed_allocation
from apps.license.services.plan_enforcement import (
    plan_line_status_for, plan_line_status_for_many, save_plan_lines_for_license,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def committed_allocation():
    user = get_user_model().objects.create_user(username="committed-allotment")
    for name in ("LICENSE_MANAGER", "ALLOTMENT_MANAGER"):
        user.groups.add(Group.objects.get_or_create(name=name)[0])
    client = APIClient()
    client.force_authenticate(user)
    company = CompanyModel.objects.create(iec="8812340095", name="Allocation Acceptance Exporter")
    norm = SionNormClassModel.objects.create(
        head_norm=HeadSIONNormsModel.objects.create(name="Composite materials"),
        norm_class="TEST-A953",
        is_active=True,
    )
    licence = LicenseDetailsModel.objects.create(
        license_number="TEST-A953-ALLOTMENT",
        exporter=company,
        license_date=date.today() - timedelta(days=10),
        license_expiry_date=date.today() + timedelta(days=10),
    )
    LicenseExportItemModel.objects.create(license=licence, norm_class=norm, cif_fc=Decimal("1000.00"))
    sources = [
        LicenseImportItemsModel.objects.create(
            license=licence,
            serial_number=serial_number,
            description="Composite binder",
            quantity=Decimal("100.000"),
            available_quantity=Decimal("100.000"),
            cif_fc=Decimal("250.00"),
        )
        for serial_number in (1, 2)
    ]
    target = ItemNameModel.objects.create(name="Composite fibre")
    group = client.post(reverse("license:import-item-groups-list"), {
        "license": licence.pk,
        "sion": norm.pk,
        "name": "Composite binders",
        "members": [{"import_item": source.pk} for source in sources],
    }, format="json")
    assert group.status_code == 201, group.data
    response = client.post(reverse("license:allocation-configurations-list"), {
        "license": licence.pk,
        "sion": norm.pk,
        "name": "Composite binder percentage allocation",
        "allocation_method": "PERCENTAGE_SPLIT",
        "percentage_basis": "INITIAL_TOTAL_IMPORT_QUANTITY",
        "shortfall_behaviour": "KEEP_UNALLOCATED",
        "config": {"source_group_id": group.data["id"]},
        "targets": [{"target_item": target.pk, "name": target.name, "priority": 1, "percentage": "40.0000", "unit_price": "2.50"}],
        "price_bands": [],
    }, format="json")
    assert response.status_code == 201, response.data
    configuration_id = response.data["id"]
    response = client.post(reverse("license:allocation-configurations-publish", args=[configuration_id]), {}, format="json")
    assert response.status_code == 200, response.data
    return client, company, licence, norm, sources, target, configuration_id


def _commit(client, configuration_id, source):
    response = client.post(reverse("license:allocation-configurations-commit-run", args=[configuration_id]), {
        "source": {"source_import_item": source.pk},
    }, format="json")
    assert response.status_code == 201, response.data
    detail = AllocationDetail.objects.get(run_id=response.data["run"], source_import_item=source)
    assert detail.source_group.members.filter(import_item=source, is_active=True).exists()
    plan = LicenseItemPlan.objects.get(allocation_provenance__allocation_detail_id=detail.pk)
    assert plan.planned_quantity == Decimal("40.000")
    assert plan.planned_cif_fc == Decimal("100.00")
    return detail, plan


def _allocate(client, allotment, source, target, quantity, cif, key):
    return client.post(f"/api/allotment-actions/{allotment.pk}/allocate-items/", {
        "allocations": [{
            "item_id": source.pk,
            "planning_target_item_id": target.pk,
            "allocation_basis": "PLAN",
            "search_mode": "PLAN",
            "qty": quantity,
            "cif_fc": cif,
        }],
    }, format="json", HTTP_IDEMPOTENCY_KEY=key)


def _candidate_rows(client, allotment, licence, norm, target):
    response = client.get(f"/api/allotment-actions/{allotment.pk}/available-licenses/", {
        "debit_based_on": "PLAN",
        "license_number": licence.license_number,
        "sion": norm.norm_class,
        "planning_target_item_id": target.pk,
    })
    assert response.status_code == 200, response.data
    return {row["import_item_id"]: row for row in response.data["available_items"]}


def test_each_committed_plan_uses_only_its_original_item_and_reservations(committed_allocation):
    client, company, licence, norm, sources, target, configuration_id = committed_allocation
    original_source, sibling = sources
    first = AllotmentModel.objects.create(company=company, required_quantity=Decimal("60.000"))
    second = AllotmentModel.objects.create(company=company, required_quantity=Decimal("60.000"))
    first_detail, first_plan = _commit(client, configuration_id, original_source)

    wrong_source = _allocate(client, first, sibling, target, "10.000", "20.00", "wrong-source")
    assert wrong_source.status_code == 400, wrong_source.data
    assert set(_candidate_rows(client, first, licence, norm, target)) == {original_source.pk}
    _, sibling_plan = _commit(client, configuration_id, sibling)

    response = _allocate(client, first, original_source, target, "10.000", "20.00", "first-reservation")
    assert response.status_code == 201, response.data
    replay = _allocate(client, first, original_source, target, "10.000", "20.00", "first-reservation")
    assert replay.status_code == 201, replay.data
    assert replay.json() == response.json()
    assert response.data["created_items"][0]["plan_line_id"] == first_plan.pk
    assert response.data["created_items"][0]["allocation_detail_id"] == first_detail.pk
    assert response.data["allotment"]["allotment_details"][0]["source_group_id"] == first_detail.source_group_id
    assert AllotmentItems.objects.filter(allotment=first, plan_line=first_plan, qty=Decimal("10.000")).count() == 1
    conflict = _allocate(client, first, original_source, target, "11.000", "20.00", "first-reservation")
    assert conflict.status_code == 409, conflict.data

    response = _allocate(client, second, original_source, target, "5.000", "40.00", "second-reservation")
    assert response.status_code == 201, response.data
    response = _allocate(client, second, sibling, target, "12.000", "25.00", "sibling-reservation")
    assert response.status_code == 201, response.data
    assert response.data["created_items"][0]["plan_line_id"] == sibling_plan.pk
    over_cif = _allocate(client, second, original_source, target, "2.000", "40.01", "over-cif")
    assert over_cif.status_code == 400, over_cif.data
    assert over_cif.data["errors"][0]["code"] == "ALLOTMENT_CIF_EXCEEDS_PLAN"
    over_qty = _allocate(client, second, original_source, target, "25.001", "10.00", "over-qty")
    assert over_qty.status_code == 400, over_qty.data
    assert over_qty.data["errors"][0]["code"] == "ALLOTMENT_QTY_EXCEEDS_PLAN"

    # Canonical plan regeneration must preserve committed plan and ledger identity.
    save_plan_lines_for_license(licence, [])
    first_plan.refresh_from_db()
    assert first_plan.allocation_provenance["allocation_detail_id"] == first_detail.pk
    assert AllotmentItems.objects.filter(plan_line=first_plan).count() == 2
    statuses = plan_line_status_for_many([first_plan, sibling_plan])
    assert statuses[first_plan.pk] == plan_line_status_for(first_plan)
    assert statuses[sibling_plan.pk] == plan_line_status_for(sibling_plan)
    assert sum(row["used_quantity"] for row in statuses.values()) == Decimal("27.000")
    assert sum(row["used_cif_fc"] for row in statuses.values()) == Decimal("85.00")
    assert sum(row["remaining_quantity"] for row in statuses.values()) == Decimal("53.000")
    assert sum(row["remaining_cif_fc"] for row in statuses.values()) == Decimal("115.00")

    row = AllotmentItems.objects.get(allotment=first, item=original_source)
    deleted = client.delete(f"/api/allotment-actions/{first.pk}/delete-item/{row.pk}/")
    assert deleted.status_code == 200, deleted.data
    rows = _candidate_rows(client, second, licence, norm, target)
    assert Decimal(rows[original_source.pk]["remaining_quantity"]) == Decimal("35.000")
    assert Decimal(rows[original_source.pk]["remaining_cif_fc"]) == Decimal("60.00")
    assert Decimal(rows[sibling.pk]["remaining_quantity"]) == Decimal("28.000")
    assert Decimal(rows[sibling.pk]["remaining_cif_fc"]) == Decimal("75.00")


def test_partial_linked_boe_releases_only_its_own_source_reservation(committed_allocation):
    client, company, _, _, sources, target, configuration_id = committed_allocation
    source, sibling = sources
    _, plan = _commit(client, configuration_id, source)
    _, sibling_plan = _commit(client, configuration_id, sibling)
    allotment = AllotmentModel.objects.create(company=company, required_quantity=Decimal("80.000"))
    for item in sources:
        response = _allocate(client, allotment, item, target, "30.000", "75.00", f"reserve-{item.pk}")
        assert response.status_code == 201, response.data

    boe = BillOfEntryModel.objects.create(
        company=company,
        bill_of_entry_number="COMMITTED-ALLOTMENT-BOE",
        bill_of_entry_date=date.today(),
        planning_target_item=target,
    )
    boe.allotment.add(allotment)
    row = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=source, qty=Decimal("15.000"), cif_fc=Decimal("30.00"),
    )
    utilisation = bind_row_details_to_committed_allocation(row)
    assert utilisation.plan_line_id == plan.pk
    statuses = plan_line_status_for_many([plan, sibling_plan])
    status = statuses[plan.pk]
    assert status["allotted_quantity"] == Decimal("0.000")
    assert status["allotted_cif_fc"] == Decimal("0.00")
    assert status["boe_quantity"] == Decimal("15.000")
    assert status["boe_cif_fc"] == Decimal("30.00")
    assert status["remaining_quantity"] == Decimal("25.000")
    assert status["remaining_cif_fc"] == Decimal("70.00")
    assert statuses[sibling_plan.pk]["allotted_quantity"] == Decimal("30.000")
    assert statuses[sibling_plan.pk]["allotted_cif_fc"] == Decimal("75.00")
    assert statuses[sibling_plan.pk]["remaining_quantity"] == Decimal("10.000")
    assert statuses[sibling_plan.pk]["remaining_cif_fc"] == Decimal("25.00")
    consumed_retry = _allocate(client, allotment, source, target, "5.000", "10.00", "amend-consumed")
    assert consumed_retry.status_code == 400, consumed_retry.data
    assert consumed_retry.data["errors"][0]["code"] == "ALLOTMENT_RESERVATION_ALREADY_CONSUMED"
    assert AllotmentItems.objects.get(allotment=allotment, item=source).qty == Decimal("30.000")

    row.delete()
    status = plan_line_status_for(plan)
    assert status["allotted_quantity"] == Decimal("30.000")
    assert status["allotted_cif_fc"] == Decimal("75.00")
    assert status["boe_quantity"] == Decimal("0.000")
    assert status["boe_cif_fc"] == Decimal("0.00")
    assert status["remaining_quantity"] == Decimal("10.000")
    assert status["remaining_cif_fc"] == Decimal("25.00")


def test_allotment_cannot_round_past_fractional_boe_cif_residual(committed_allocation):
    client, company, _, _, sources, target, configuration_id = committed_allocation
    source = sources[0]
    _, plan = _commit(client, configuration_id, source)
    allotment = AllotmentModel.objects.create(company=company, required_quantity=Decimal("50.000"))
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="COMMITTED-BOE-PRECISION",
        bill_of_entry_date=date.today(), planning_target_item=target,
    )
    row = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=source, qty=Decimal("10.000"), cif_fc=Decimal("89.994"),
    )
    bind_row_details_to_committed_allocation(row)
    assert plan_line_status_for(plan)["remaining_cif_fc"] == Decimal("10.006")

    rounded_overuse = _allocate(client, allotment, source, target, "1.000", "10.005", "precision")
    assert rounded_overuse.status_code == 400, rounded_overuse.data
    assert rounded_overuse.data["errors"][0]["code"] == "INVALID_ALLOTMENT_AMOUNT"
    assert not AllotmentItems.objects.filter(allotment=allotment).exists()
    accepted = _allocate(client, allotment, source, target, "1.000", "10.00", "exact-precision")
    assert accepted.status_code == 201, accepted.data
    assert plan_line_status_for(plan)["remaining_cif_fc"] == Decimal("0.006")
