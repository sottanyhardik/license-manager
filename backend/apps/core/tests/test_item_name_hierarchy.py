import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.core.models import ItemNameModel

URL = "/api/masters/item-names/"


@pytest.fixture
def client(db, settings):
    settings.MDS_ENABLED = False
    user = get_user_model().objects.create_superuser("item-name-admin", "admin@example.test", "password")
    api = APIClient()
    api.force_authenticate(user)
    return api


def test_master_lists_active_children_and_preserves_standalone_items(client):
    parent_response = client.post(URL, {"name": "Vegetable oils"}, format="json")
    assert parent_response.status_code == 201, parent_response.data
    parent = parent_response.data["id"]
    standalone_response = client.post(URL, {"name": "Coffee"}, format="json")
    assert standalone_response.status_code == 201, standalone_response.data
    assert standalone_response.data["sub_items"] == []

    children = []
    for name in ("Olive oil", "Palm oil"):
        child = client.post(URL, {"name": name, "parent": parent}, format="json")
        assert child.status_code == 201, child.data
        assert child.data["parent_name"] == "Vegetable oils"
        children.append({"id": child.data["id"], "name": name})
    hidden = ItemNameModel.objects.create(name="Coconut oil", parent_id=parent, is_active=False)
    ItemNameModel.objects.create(name="Archived oil", parent_id=parent, is_tombstone=True)
    archived_parent = ItemNameModel.objects.create(name="Archived parent", is_tombstone=True)

    parent_details = client.get(f"{URL}{parent}/")
    assert parent_details.data["sub_items"] == children
    parent_choices = client.get(f"{URL}?top_level=true&is_active=true").data["results"]
    assert {row["id"] for row in parent_choices}.isdisjoint(
        [hidden.pk, archived_parent.pk, *(child["id"] for child in children)]
    )
    assert client.delete(f"{URL}{parent}/").status_code == 400
    assert client.post(URL, {"name": "New oil", "parent": archived_parent.pk}, format="json").status_code == 400


def test_master_guards_canonical_relationships_and_normalized_duplicates(client):
    parent = ItemNameModel.objects.create(name="Vegetable oils")
    standalone = ItemNameModel.objects.create(name="Olive oil")
    attach = client.patch(f"{URL}{standalone.pk}/", {"parent": parent.pk}, format="json")
    assert attach.status_code == 200, attach.data
    standalone.refresh_from_db()
    assert standalone.parent_id == parent.pk

    for payload, field in [
        ({"name": "  OLIVE  OIL ", "parent": parent.pk}, "name"),
        ({"name": "Nested oil", "parent": standalone.pk}, "parent"),
    ]:
        response = client.post(URL, payload, format="json")
        assert response.status_code == 400
        assert field in response.data
    assert client.patch(f"{URL}{standalone.pk}/", {"parent": None}, format="json").status_code == 400

    with pytest.raises(IntegrityError), transaction.atomic():
        ItemNameModel.objects.create(name="OLIVE   OIL", parent=parent)


def test_attach_preserves_independent_mapping_and_saved_split(client):
    from datetime import date

    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan

    parent = ItemNameModel.objects.create(name="Rutile")
    child = ItemNameModel.objects.create(name="Rutile Grade A")
    licence = LicenseDetailsModel.objects.create(
        license_number="GROUP-ATTACH", license_date=date.today(), license_expiry_date=date.today(),
    )
    source = LicenseImportItemsModel.objects.create(license=licence, quantity=100, cif_fc=200)
    source.items.add(child)
    plan = LicenseItemPlan.objects.create(import_item=source, item_name=child, planned_quantity=25)

    for _ in range(2):
        response = client.patch(f"{URL}{child.pk}/", {"parent": parent.pk}, format="json")
        assert response.status_code == 200, response.data
        assert list(source.items.values_list("pk", flat=True)) == [child.pk]
    plan.refresh_from_db()
    assert plan.item_name_id == child.pk and plan.planned_quantity == 25


def test_unmap_retires_active_identity_without_rewriting_posted_boe(client):
    from datetime import date

    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    from apps.core.constants import DEBIT
    from apps.core.models import CompanyModel
    from apps.license.models import ImportItemMappingApproval, LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan
    from apps.license.services.product_intelligence.import_item_approval import exact_hash
    from apps.license.services.product_intelligence.mapping_workspace import pending_occurrences

    parent = ItemNameModel.objects.create(name="Rutile")
    child = ItemNameModel.objects.create(name="Rutile Grade A")
    company = CompanyModel.objects.create(name="Rutile Exporter", iec="RUTILE01")
    licence = LicenseDetailsModel.objects.create(
        license_number="GROUP-APPROVE", license_date=date.today(), license_expiry_date=date.today(),
        exporter=company,
    )
    description = "Previously approved product wording"
    source = LicenseImportItemsModel.objects.create(license=licence, description=description)
    source.items.add(child)
    approval = ImportItemMappingApproval.objects.create(
        description=description, description_key=description, key_hash=exact_hash(description),
        item=child, status=ImportItemMappingApproval.USER_APPROVED,
    )
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="RUTILE-BOE", bill_of_entry_date=date.today(),
        exchange_rate=80, product_name=description,
    )
    debit = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=source, transaction_type=DEBIT, attributed_sub_item=child, qty=3,
    )
    plan = LicenseItemPlan.objects.create(import_item=source, item_name=child, planned_quantity=25)

    response = client.patch(f"{URL}{child.pk}/", {"parent": parent.pk}, format="json")

    assert response.status_code == 200, response.data
    approval.refresh_from_db()
    assert approval.item_id == child.pk and approval.is_active
    path = f"{URL}{child.pk}/"
    preview = client.get(f"{path}deletion-preview/").data
    assert preview["independent_mappings"] == 1
    assert preview["open_planning_rows"] == preview["posted_boe_references"] == 1
    assert client.delete(path).status_code == 400
    assert client.delete(path, {"choice": "map_to_parent", "preview_token": preview["preview_token"]}, format="json").status_code == 400
    result = client.delete(path, {"choice": "unmap", "preview_token": preview["preview_token"]}, format="json")
    assert result.status_code == 204, result.data

    approval.refresh_from_db()
    source.refresh_from_db()
    plan.refresh_from_db()
    debit.refresh_from_db()
    assert not approval.is_active and approval.item_id == child.pk
    assert not source.items.exists() and source.mapping_reapproval_required
    assert pending_occurrences()[(description, "")] == 1
    assert plan.planned_quantity == 25 and plan.allocation_provenance["item_name_review"]["choice"] == "unmap"
    assert debit.attributed_sub_item_id == child.pk and debit.qty == 3
    assert debit.bill_of_entry.product_name == description
    assert client.get(path).status_code == 404


def test_map_to_parent_only_removes_a_child_link_verified_by_parent_override(client):
    from datetime import date

    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, ProductIntelAuditEvent
    from apps.license.models.description_mapping import ImportItemNameOverride

    parent = ItemNameModel.objects.create(name="Packing Material")
    child = ItemNameModel.objects.create(name="PP", parent=parent)
    licence = LicenseDetailsModel.objects.create(
        license_number="VERIFIED-RETIREMENT", license_date=date.today(), license_expiry_date=date.today(),
    )
    source = LicenseImportItemsModel.objects.create(license=licence, quantity=100)
    source.items.add(parent, child)
    ImportItemNameOverride.objects.create(import_item=source, item_ids=[parent.pk])
    plan = LicenseItemPlan.objects.create(import_item=source, item_name=child, planned_quantity=25)
    path = f"{URL}{child.pk}/"

    preview = client.get(f"{path}deletion-preview/").data
    assert preview["verified_parent_mappings"] == 1 and preview["can_map_to_parent"]
    independent = LicenseImportItemsModel.objects.create(license=licence, serial_number=1)
    independent.items.add(child)
    payload = {"choice": "map_to_parent", "preview_token": preview["preview_token"]}
    assert client.delete(path, payload, format="json").status_code == 400
    assert source.items.count() == 2 and independent.items.filter(pk=child.pk).exists()
    independent.items.remove(child)

    result = client.delete(path, payload, format="json")
    assert result.status_code == 204, result.data
    assert list(source.items.values_list("pk", flat=True)) == [parent.pk]
    plan.refresh_from_db()
    assert plan.planned_quantity == 25 and plan.item_name_id == child.pk
    event = ProductIntelAuditEvent.objects.get(action="item_name_child_retired")
    assert event.detail["choice"] == "map_to_parent"
    assert event.detail["mapping_changes"][0]["new_item_ids"] == [parent.pk]


def test_pp_parent_reassignment_blocks_independent_pp_on_another_licence(client):
    from datetime import date

    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan, ProductIntelAuditEvent
    from apps.license.services.planning_item_groups import configured_planning_children

    packing = ItemNameModel.objects.create(name="Packing Material")
    pp = ItemNameModel.objects.create(name="PP", parent=packing)
    grouped_licence = LicenseDetailsModel.objects.create(
        license_number="PACKING-MATERIAL-LIC", license_date=date.today(), license_expiry_date=date.today(),
    )
    direct_licence = LicenseDetailsModel.objects.create(
        license_number="DIRECT-PP-LIC", license_date=date.today(), license_expiry_date=date.today(),
    )
    grouped = LicenseImportItemsModel.objects.create(license=grouped_licence, quantity=100)
    grouped.items.add(packing)
    independent = LicenseImportItemsModel.objects.create(license=direct_licence, quantity=50)
    independent.items.add(pp)
    plan = LicenseItemPlan.objects.create(import_item=grouped, item_name=pp, planned_quantity=25)
    path = f"{URL}{pp.pk}/"

    preview = client.get(f"{path}deletion-preview/").data
    assert preview["verified_parent_mappings"] == 1
    assert preview["independent_mappings"] == 1
    assert preview["open_planning_rows"] == 1
    assert preview["can_map_to_parent"] is False

    response = client.delete(path, {
        "choice": "map_to_parent", "preview_token": preview["preview_token"],
    }, format="json")

    assert response.status_code == 400
    assert list(grouped.items.values_list("pk", flat=True)) == [packing.pk]
    assert list(independent.items.values_list("pk", flat=True)) == [pp.pk]
    expanded = configured_planning_children([grouped, independent])
    assert [child["id"] for child in expanded[grouped.pk]] == [pp.pk]
    assert independent.pk not in expanded
    plan.refresh_from_db()
    assert plan.planned_quantity == 25 and plan.item_name_id == pp.pk
    assert "item_name_review" not in plan.allocation_provenance
    pp.refresh_from_db()
    assert pp.is_active and not pp.is_tombstone
    assert not ProductIntelAuditEvent.objects.filter(action="item_name_child_retired").exists()


@pytest.mark.parametrize("choice", ["map_to_parent", "unmap"])
def test_child_retirement_across_planning_allotment_mapping_boe_and_pivot(client, choice):
    from datetime import date, timedelta
    from decimal import Decimal

    from apps.allotment.models import AllotmentItems, AllotmentModel
    from apps.bill_of_entry.models import BillOfEntryModel, RowDetails
    from apps.core.constants import DEBIT
    from apps.core.models import CompanyModel, HeadSIONNormsModel, SionNormClassModel
    from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan
    from apps.license.services.balance_calculator import LicenseBalanceCalculator
    from apps.license.services.item_pivot_service import ItemPivotService
    from apps.license.services.plan_lifecycle import ACTIVE_PLAN, NO_ACTIVE_PLAN, get_current_allocation_plan
    from apps.license.services.planning_item_groups import configured_planning_children
    from apps.license.services.product_intelligence.mapping_workspace import pending_occurrences

    company = CompanyModel.objects.create(name="Polymer Importer", iec="POLYMER001")
    parent = ItemNameModel.objects.create(name="Packing Material")
    child = ItemNameModel.objects.create(name="PP", parent=parent)
    sibling = ItemNameModel.objects.create(name="PET", parent=parent)
    head = HeadSIONNormsModel.objects.create(name="Retirement example")
    sion = SionNormClassModel.objects.create(norm_class="TESTRET", head_norm=head)
    licence = LicenseDetailsModel.objects.create(
        license_number="RETIREMENT-CROSS-MODULE", license_date=date.today(),
        license_expiry_date=date.today() + timedelta(days=90), exporter=company,
    )
    LicenseExportItemModel.objects.create(license=licence, norm_class=sion, cif_fc=1000)
    source = LicenseImportItemsModel.objects.create(
        license=licence, description="Packing material entitlement", quantity=100, available_quantity=100, cif_fc=200,
    )
    source.items.add(parent)
    plan = LicenseItemPlan.objects.create(
        import_item=source, item_name=child, planned_quantity=30, planned_cif_fc=60, unit_price=2,
    )
    boe = BillOfEntryModel.objects.create(
        company=company, bill_of_entry_number="CROSS-MODULE-BOE", bill_of_entry_date=date.today(),
        exchange_rate=80, product_name="Original PP product description", planning_target_item=child,
    )
    debit = RowDetails.objects.create(
        bill_of_entry=boe, sr_number=source, transaction_type=DEBIT, attributed_sub_item=child, qty=10, cif_fc=20,
    )
    allotment = AllotmentModel.objects.create(company=company, item_name="Original PP allotment")
    allocation = AllotmentItems.objects.create(
        allotment=allotment, item=source, planning_target_item=child, plan_line=plan, qty=5, cif_fc=10,
    )
    independent = None
    if choice == "unmap":
        independent_licence = LicenseDetailsModel.objects.create(
            license_number="RETIREMENT-UNMAPPED", license_date=date.today(), license_expiry_date=date.today(),
        )
        independent = LicenseImportItemsModel.objects.create(license=independent_licence, description="Direct PP")
        independent.items.add(child)

    def balance():
        return LicenseBalanceCalculator.calculate_financial_balance(
            LicenseDetailsModel.objects.get(pk=licence.pk)
        )

    def allocation_status():
        return get_current_allocation_plan(
            license=licence, license_item=source, sion=sion.norm_class, planning_target_item=child,
        )[0]

    before = balance()
    assert allocation_status() == ACTIVE_PLAN
    path = f"{URL}{child.pk}/"
    preview = client.get(f"{path}deletion-preview/").data
    assert preview["verified_parent_mappings"] == preview["open_planning_rows"] == 1
    assert preview["posted_boe_references"] == preview["posted_allotment_references"] == 1
    assert preview["independent_mappings"] == (1 if independent else 0)
    response = client.delete(path, {"choice": choice, "preview_token": preview["preview_token"]}, format="json")
    assert response.status_code == 204, response.data

    assert allocation_status() == NO_ACTIVE_PLAN
    plan.refresh_from_db()
    debit.refresh_from_db()
    allocation.refresh_from_db()
    assert (plan.item_name_id, plan.planned_quantity, plan.planned_cif_fc) == (child.pk, 30, 60)
    assert plan.allocation_provenance["item_name_review"]["choice"] == choice
    assert (debit.attributed_sub_item_id, debit.qty, debit.cif_fc) == (child.pk, 10, 20)
    assert debit.bill_of_entry.product_name == "Original PP product description"
    assert (allocation.planning_target_item_id, allocation.qty, allocation.cif_fc) == (child.pk, 5, 10)
    assert allocation.allotment.item_name == "Original PP allotment"
    assert list(source.items.values_list("pk", flat=True)) == [parent.pk]
    assert configured_planning_children([source])[source.pk] == [
        {"id": sibling.pk, "name": sibling.name, "parent_id": parent.pk},
    ]
    if independent:
        assert not independent.items.exists()
        assert pending_occurrences()[("Direct PP", "")] == 1

    report = ItemPivotService.build([licence])["groups"][0]["licenses"][0]
    group, = report["item_name_groups"]
    historical = next(row for row in group["children"] if row["item_name_id"] == child.pk)
    assert not historical["is_active"]
    assert {(row["kind"], row["row_id"]) for row in historical["transactions"]} == {
        ("BOE", debit.pk), ("ALLOTMENT", allocation.pk),
    }
    assert Decimal(group["entitlement_qty"]) == 100
    assert Decimal(group["child_planned_qty"]) == 30
    assert Decimal(group["remaining_qty"]) == 85
    assert balance() == before


def test_ambiguous_open_plan_blocks_parent_reassignment_even_without_direct_child_mapping(client):
    from datetime import date

    from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, LicenseItemPlan

    parent = ItemNameModel.objects.create(name="Packing Material")
    child = ItemNameModel.objects.create(name="PP", parent=parent)
    other = ItemNameModel.objects.create(name="Other Item Name")
    licence = LicenseDetailsModel.objects.create(
        license_number="AMBIGUOUS-PLANNING", license_date=date.today(), license_expiry_date=date.today(),
    )
    source = LicenseImportItemsModel.objects.create(license=licence, quantity=100)
    source.items.add(parent, other)
    plan = LicenseItemPlan.objects.create(import_item=source, item_name=child, planned_quantity=25)
    path = f"{URL}{child.pk}/"

    preview = client.get(f"{path}deletion-preview/").data
    assert preview["independent_mappings"] == preview["verified_parent_mappings"] == 0
    assert preview["open_planning_rows"] == 1
    assert preview["can_map_to_parent"] is False
    response = client.delete(path, {
        "choice": "map_to_parent", "preview_token": preview["preview_token"],
    }, format="json")

    assert response.status_code == 400
    assert set(source.items.values_list("pk", flat=True)) == {parent.pk, other.pk}
    plan.refresh_from_db()
    assert plan.planned_quantity == 25 and "item_name_review" not in plan.allocation_provenance
